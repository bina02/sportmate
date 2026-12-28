from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.enums import (
    BookingStatus,
    CancelReason,
    GameStatus,
    JoinPolicy,
    ParticipationStatus,
    UrgentCallStatus,
)
from app.models import Game, Participation, Sport, UrgentCall, Venue
from app.models._types import Geography
from app.models.game import LIVE_GAME_STATUSES
from app.models.participation import ACTIVE_STATUSES
from app.repositories.block_repository import blocked_ids
from app.repositories.friendship_repository import friend_ids

# First key of the advisory lock that guards a game's seats; the second is the game id.
_SEAT_LOCK_CLASS = 1


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lng: float


@dataclass(frozen=True)
class GameFilters:
    starts_from: datetime
    starts_before: datetime | None = None
    sport: str | None = None
    # Games of any of these sports (codes); combined with `sport` when both are given.
    sports: tuple[str, ...] = ()
    area: str | None = None
    statuses: tuple[GameStatus, ...] = LIVE_GAME_STATUSES
    only_with_seats: bool = False
    # The signed-in viewer: games hosted by users they blocked are left out.
    viewer_id: int | None = None
    # Only games a friend of the viewer hosts or has joined.
    only_with_friends: bool = False
    # Leave out the games the viewer hosts, is in, waits for or has asked to join.
    exclude_viewers_own: bool = False
    # Measure each game's distance from here (metres).
    near: GeoPoint | None = None
    # Only games within this many metres of `near`.
    within_m: float | None = None
    # Nearest first instead of soonest first. Needs `near`.
    order_by_distance: bool = False
    # Also games already under way whose host is calling for substitutes (急募) at
    # this moment, whatever `starts_from` and `only_with_seats` say. They come first.
    urgent_at: datetime | None = None


def _point(lng: ColumnElement, lat: ColumnElement) -> ColumnElement:
    # Same expression as the GiST indexes on games and venues (models/_types.py).
    return cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography())


def _game_point() -> ColumnElement:
    """Where a game takes place (its pinned spot, else its venue), as ix_games_point
    indexes it. NULL if neither has one."""
    return _point(Game.point_lng, Game.point_lat)


def _with_relations(stmt: Select[tuple[Game]]) -> Select[tuple[Game]]:
    # One SELECT with joins for sport, venue and host; the host's sports are not needed.
    return stmt.options(
        joinedload(Game.sport),
        joinedload(Game.venue),
        joinedload(Game.host),
    )


class GameRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, game: Game) -> None:
        self._session.add(game)

    async def get(self, game_id: int) -> Game | None:
        stmt = _with_relations(select(Game).where(Game.id == game_id))
        return await self._session.scalar(stmt.execution_options(populate_existing=True))

    async def titles(self, game_ids: Collection[int]) -> dict[int, str]:
        if not game_ids:
            return {}
        rows = await self._session.execute(select(Game.id, Game.title).where(Game.id.in_(game_ids)))
        return {game_id: title for game_id, title in rows}

    async def lock(self, game_id: int) -> None:
        """Hold the game row until the transaction ends, so changes to one game queue up.

        `FOR NO KEY UPDATE`: the lock a plain UPDATE takes. It does not conflict with
        the `FOR KEY SHARE` locks that inserting a participation takes on its game.
        """
        await self._session.execute(
            select(Game.id).where(Game.id == game_id).with_for_update(key_share=True)
        )

    async def lock_seats(self, game_id: int, *, exclusive: bool) -> None:
        """Take the game's seat lock until the transaction ends.

        A reader-writer lock per game (a PostgreSQL advisory lock, so it does not get
        in the way of row locks). Requests that take seats share it and do not wait
        for each other. Whatever frees a seat takes it exclusively, which means that
        while a freed seat is being handed to the waitlist no application is half-way
        through deciding between "seated" and "waitlisted". See docs/waitlist.md.
        """
        lock = func.pg_advisory_xact_lock if exclusive else func.pg_advisory_xact_lock_shared
        await self._session.execute(select(lock(_SEAT_LOCK_CLASS, game_id % 2**31)))

    async def seat_state(self, game_id: int) -> Row | None:
        """Current seat numbers and status, read fresh from the database."""
        stmt = select(
            Game.capacity,
            Game.current_count,
            Game.status,
            Game.starts_at,
            Game.join_policy,
            Game.host_id,
            Game.min_players,
        ).where(Game.id == game_id)
        return (await self._session.execute(stmt)).one_or_none()

    async def host_edit_state(self, game_id: int, *, lock: bool) -> Row | None:
        """Host, status, booking and cover: what the host's edits to a game check.

        With `lock`, the game row is held (`FOR UPDATE`) until the transaction ends.
        """
        stmt = select(Game.host_id, Game.status, Game.booking_status, Game.cover_url).where(
            Game.id == game_id
        )
        if lock:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).one_or_none()

    async def edit_state(self, game_id: int, *, lock: bool) -> Row | None:
        """What a host's edit to the game is checked against (GameEditService)."""
        stmt = select(
            Game.host_id, Game.status, Game.starts_at, Game.capacity, Game.min_players
        ).where(Game.id == game_id)
        if lock:
            stmt = stmt.with_for_update()
        return (await self._session.execute(stmt)).one_or_none()

    async def apply_host_edit(
        self, game_id: int, values: dict[str, object], *, seats: bool
    ) -> None:
        """Write the host's changes. Seat changes bump the optimistic-lock version, like
        any change to seat state; changes to the words do not, so a player's application
        made meanwhile is not failed by them."""
        if seats:
            values = values | {"version": Game.version + 1}
        await self._session.execute(
            update(Game)
            .where(Game.id == game_id)
            .values(**values)
            .execution_options(synchronize_session=False)
        )

    async def set_booking(
        self,
        game_id: int,
        *,
        booking_status: BookingStatus | None = None,
        court_no: str | None = None,
    ) -> None:
        """Set whichever of the two is given; nothing when neither is."""
        values: dict[str, object] = {}
        if booking_status is not None:
            values["booking_status"] = booking_status
        if court_no:
            values["court_no"] = court_no
        if values:
            # A plain UPDATE, not the ORM: the booking is not seat state, so it must not
            # bump the optimistic-lock version and fail a player's application meanwhile.
            await self._session.execute(update(Game).where(Game.id == game_id).values(**values))

    async def set_cover(self, game_id: int, url: str | None) -> None:
        # A plain UPDATE, not the ORM: the cover is not seat state, so it must not bump
        # the optimistic-lock version and fail a player's application made meanwhile.
        await self._session.execute(update(Game).where(Game.id == game_id).values(cover_url=url))

    async def with_free_seats_and_waiters(self, now: datetime) -> list[int]:
        """Upcoming free-join games that have both a free seat and someone waiting."""
        waiting = (
            select(Participation.id)
            .where(
                Participation.game_id == Game.id,
                Participation.status == ParticipationStatus.WAITLISTED,
            )
            .exists()
        )
        stmt = (
            select(Game.id)
            .where(
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.join_policy == JoinPolicy.FREE,
                Game.starts_at > now,
                Game.current_count < Game.capacity,
                waiting,
            )
            .order_by(Game.id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def search(
        self, filters: GameFilters, *, limit: int, offset: int
    ) -> list[tuple[Game, float | None, int | None]]:
        """Matching games with their distance in metres from `filters.near` (else None)
        and, with `filters.urgent_at`, the seats an open call for substitutes still
        has (else None)."""
        distance: ColumnElement | None = None
        if filters.near is not None:
            here = _point(literal(filters.near.lng), literal(filters.near.lat))
            distance = func.ST_Distance(_game_point(), here)
        urgent: ColumnElement = null()
        upcoming: ColumnElement = Game.starts_at >= filters.starts_from
        if filters.urgent_at is not None:
            # A game has one open call at most (uq_urgent_calls_open_game).
            urgent = (
                select(UrgentCall.seats - UrgentCall.filled)
                .where(
                    UrgentCall.game_id == Game.id,
                    UrgentCall.status == UrgentCallStatus.OPEN,
                    UrgentCall.closes_at > filters.urgent_at,
                    UrgentCall.filled < UrgentCall.seats,
                )
                .scalar_subquery()
            )
            upcoming = or_(upcoming, urgent.is_not(None))
        stmt = select(Game, distance if distance is not None else literal(None), urgent).where(
            upcoming, Game.status.in_(filters.statuses)
        )
        if filters.starts_before is not None:
            stmt = stmt.where(Game.starts_at < filters.starts_before)
        if filters.sport:
            stmt = stmt.join(Game.sport).where(Sport.code == filters.sport)
        if filters.sports:
            codes = select(Sport.id).where(Sport.code.in_(filters.sports))
            stmt = stmt.where(Game.sport_id.in_(codes))
        if filters.area:
            stmt = stmt.where(Game.area == filters.area)
        if filters.only_with_seats:
            seats: ColumnElement = Game.current_count < Game.capacity
            if filters.urgent_at is not None:
                seats = or_(seats, urgent.is_not(None))
            stmt = stmt.where(seats)
        if filters.viewer_id is not None:
            stmt = stmt.where(Game.host_id.not_in(blocked_ids(filters.viewer_id)))
            if filters.only_with_friends:
                friends = select(friend_ids(filters.viewer_id).subquery().c.id)
                friend_joined = (
                    select(Participation.id)
                    .where(
                        Participation.game_id == Game.id,
                        Participation.status == ParticipationStatus.JOINED,
                        Participation.user_id.in_(friends),
                    )
                    .exists()
                )
                # The host holds a JOINED row too, so this covers games friends host.
                stmt = stmt.where(friend_joined)
            if filters.exclude_viewers_own:
                mine = (
                    select(Participation.id)
                    .where(
                        Participation.game_id == Game.id,
                        Participation.user_id == filters.viewer_id,
                        Participation.status.in_(ACTIVE_STATUSES),
                    )
                    .exists()
                )
                stmt = stmt.where(Game.host_id != filters.viewer_id, ~mine)
        if filters.near is not None and filters.within_m is not None:
            here = _point(literal(filters.near.lng), literal(filters.near.lat))
            stmt = stmt.where(func.ST_DWithin(_game_point(), here, filters.within_m))
        if filters.urgent_at is not None:
            # Calls for substitutes last minutes: they go before everything else.
            stmt = stmt.order_by(urgent.is_(None))
        if filters.order_by_distance and distance is not None:
            # Games with no coordinates at all go last.
            stmt = stmt.order_by(distance.asc().nulls_last(), Game.starts_at, Game.id)
        else:
            stmt = stmt.order_by(Game.starts_at, Game.id)
        stmt = _with_relations(stmt.limit(limit).offset(offset))
        rows = (await self._session.execute(stmt)).unique().all()
        return [
            (game, None if d is None else float(d), None if u is None else int(u))
            for game, d, u in rows
        ]

    async def refresh_venue_points(self) -> None:
        """Copy each venue's coordinates onto the games held there (`Game.point_*`).

        For when venues are placed or moved, e.g. by the seed.
        """
        await self._session.execute(
            update(Game)
            .where(
                Game.venue_id == Venue.id,
                Game.location_lat.is_(None),
                or_(
                    Game.point_lat.is_distinct_from(Venue.lat),
                    Game.point_lng.is_distinct_from(Venue.lng),
                ),
            )
            .values(point_lat=Venue.lat, point_lng=Venue.lng)
            .execution_options(synchronize_session=False)
        )

    async def finish(self, game_id: int) -> bool:
        """Mark a game that took place as FINISHED. False if it no longer was live."""
        result = await self._session.execute(
            update(Game)
            .where(Game.id == game_id, Game.status.in_(LIVE_GAME_STATUSES))
            .values(status=GameStatus.FINISHED, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def cancel(self, game_id: int, reason: CancelReason, note: str | None = None) -> bool:
        """Call off a live game. False if it was no longer live."""
        result = await self._session.execute(
            update(Game)
            .where(Game.id == game_id, Game.status.in_(LIVE_GAME_STATUSES))
            .values(
                status=GameStatus.CANCELLED,
                cancel_reason=reason,
                cancel_note=note,
                version=Game.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def confirm_if_full(self, game_id: int) -> bool:
        """OPEN -> CONFIRMED once every seat is taken. True if this call confirmed it."""
        result = await self._session.execute(
            update(Game)
            .where(
                Game.id == game_id,
                Game.status == GameStatus.OPEN,
                Game.current_count >= Game.capacity,
            )
            .values(status=GameStatus.CONFIRMED, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def reopen_if_not_full(self, game_id: int) -> None:
        """CONFIRMED -> OPEN when a seat frees up again."""
        await self._session.execute(
            update(Game)
            .where(
                Game.id == game_id,
                Game.status == GameStatus.CONFIRMED,
                Game.current_count < Game.capacity,
            )
            .values(status=GameStatus.OPEN, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )

    async def check_minimum_players(self, now: datetime, until: datetime) -> list[int]:
        """Run the minimum-players check on games starting in (`now`, `until`].

        One UPDATE marks every due game as checked and cancels those below
        `min_players`, so each game is checked exactly once even with several workers,
        and a join racing with the check either lands before it (and counts) or sees
        the game cancelled. Returns the ids of the games cancelled by this call.
        """
        short = Game.current_count < Game.min_players
        stmt = (
            update(Game)
            .where(
                Game.min_players_checked_at.is_(None),
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at > now,
                Game.starts_at <= until,
            )
            .values(
                min_players_checked_at=now,
                status=case(
                    (short, literal(GameStatus.CANCELLED, Game.status.type)),
                    else_=Game.status,
                ),
                cancel_reason=case(
                    (short, literal(CancelReason.NOT_ENOUGH_PLAYERS, Game.cancel_reason.type)),
                    else_=Game.cancel_reason,
                ),
                version=Game.version + 1,
            )
            .returning(Game.id, Game.status)
            .execution_options(synchronize_session=False)
        )
        rows = (await self._session.execute(stmt)).all()
        return sorted(game_id for game_id, status in rows if status == GameStatus.CANCELLED)

    async def cancel_unbooked(self, now: datetime, until: datetime) -> list[int]:
        """Cancel live games starting in (`now`, `until`] whose venue is still unbooked.

        Like the minimum-players check, one UPDATE does it, so several workers never
        cancel a game twice, and a host marking the venue booked at the same moment
        either lands first (and the game stays) or finds it cancelled.
        Returns the ids of the games cancelled by this call.
        """
        stmt = (
            update(Game)
            .where(
                Game.booking_status == BookingStatus.PENDING,
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at > now,
                Game.starts_at <= until,
            )
            .values(
                status=GameStatus.CANCELLED,
                cancel_reason=CancelReason.BOOKING_NOT_MADE,
                version=Game.version + 1,
            )
            .returning(Game.id)
            .execution_options(synchronize_session=False)
        )
        return sorted((await self._session.scalars(stmt)).all())

    async def booking_pending(self, game_id: int) -> tuple[int, datetime] | None:
        """(host id, start) if the game is live and its venue is still to be booked."""
        row = (
            await self._session.execute(
                select(Game.host_id, Game.starts_at).where(
                    Game.id == game_id,
                    Game.booking_status == BookingStatus.PENDING,
                    Game.status.in_(LIVE_GAME_STATUSES),
                )
            )
        ).one_or_none()
        return None if row is None else (row.host_id, row.starts_at)
