from collections.abc import Collection, Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.enums import GameStatus, ParticipationStatus, SeatOfferStatus
from app.models import Block, Game, Participation, SeatOffer, User
from app.models.game import LIVE_GAME_STATUSES
from app.models.participation import ACTIVE_STATUSES, WAITLIST_NO_SEQ
from app.repositories.account_key_repository import same_person


class ParticipationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, participation: Participation) -> None:
        self._session.add(participation)

    async def lock_for_users(
        self, game_id: int, user_ids: Collection[int]
    ) -> dict[int, Participation]:
        """Existing rows of these users in the game, locked until the transaction ends.

        A second request for the same user (a double tap, a retry) waits here and then
        sees the first one's result instead of acting on the same stale row.
        """
        stmt = (
            select(Participation)
            .where(Participation.game_id == game_id, Participation.user_id.in_(user_ids))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rows = (await self._session.scalars(stmt)).all()
        return {row.user_id: row for row in rows}

    async def get_for_user(self, game_id: int, user_id: int) -> Participation | None:
        stmt = (
            select(Participation)
            .where(Participation.game_id == game_id, Participation.user_id == user_id)
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def lock(self, participation_id: int) -> Participation | None:
        stmt = (
            select(Participation)
            .where(Participation.id == participation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def lock_group(
        self, game_id: int, group_id: UUID, status: ParticipationStatus
    ) -> Sequence[Participation]:
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.group_id == group_id,
                Participation.status == status,
            )
            .order_by(Participation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def lock_joined(self, game_id: int) -> Sequence[Participation]:
        """Everyone holding a seat in the game, locked."""
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.JOINED,
            )
            .order_by(Participation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def list_joined(self, game_id: int) -> Sequence[Participation]:
        """Everyone holding a seat, with their user, in arrival order.

        Bounded by the game's capacity, unlike the waitlist and pending requests.
        """
        return await self.list_with_status(game_id, ParticipationStatus.JOINED)

    async def list_with_status(
        self,
        game_id: int,
        status: ParticipationStatus,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> Sequence[Participation]:
        """Rows of one status with their user: the waitlist in line order, others in
        arrival order. `limit`/`offset` page through a long waitlist or request list."""
        if status == ParticipationStatus.WAITLISTED:
            order = (Participation.waitlist_no.asc().nulls_first(), Participation.id)
        else:
            order = (Participation.joined_at, Participation.id)
        stmt = (
            select(Participation)
            .where(Participation.game_id == game_id, Participation.status == status)
            .options(joinedload(Participation.user))
            .order_by(*order)
            .limit(limit)
            .offset(offset)
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def active_of_user(self, game_id: int, user_id: int) -> Participation | None:
        """The user's own row if they are joined, waiting or pending, with their user."""
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.user_id == user_id,
                Participation.status.in_(ACTIVE_STATUSES),
            )
            .options(joinedload(Participation.user))
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def active_in_group(self, game_id: int, group_id: UUID) -> Sequence[Participation]:
        """Everyone still in a group that applied together, with their user."""
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.group_id == group_id,
                Participation.status.in_(ACTIVE_STATUSES),
            )
            .options(joinedload(Participation.user))
            .order_by(Participation.joined_at, Participation.id)
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def count_by_status(self, game_id: int) -> dict[ParticipationStatus, int]:
        """How many rows the game has in each active status (absent: none)."""
        stmt = (
            select(Participation.status, func.count())
            .where(Participation.game_id == game_id, Participation.status.in_(ACTIVE_STATUSES))
            .group_by(Participation.status)
        )
        return {status: count for status, count in (await self._session.execute(stmt)).all()}

    async def pending_counts(self, game_ids: Collection[int]) -> dict[int, int]:
        """Requests waiting for the host, per game; games with none are absent."""
        if not game_ids:
            return {}
        stmt = (
            select(Participation.game_id, func.count())
            .where(
                Participation.game_id.in_(game_ids),
                Participation.status == ParticipationStatus.PENDING,
            )
            .group_by(Participation.game_id)
        )
        return {game_id: count for game_id, count in (await self._session.execute(stmt)).all()}

    async def lock_waiting(self, game_id: int) -> list[list[Participation]]:
        """Groups on the waitlist that hold no seat offer, first in line first, locked."""
        has_offer = (
            select(SeatOffer.id)
            .where(
                SeatOffer.participation_id == Participation.id,
                SeatOffer.status == SeatOfferStatus.OFFERED,
            )
            .exists()
        )
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.WAITLISTED,
                ~has_offer,
            )
            .order_by(Participation.waitlist_no, Participation.id)
            .with_for_update(of=Participation)
            .execution_options(populate_existing=True)
        )
        groups: dict[int | None, list[Participation]] = {}
        for row in (await self._session.scalars(stmt)).all():
            groups.setdefault(row.waitlist_no, []).append(row)
        return list(groups.values())

    async def live_games_overlapping(
        self, user_id: int, starts_at: datetime, ends_at: datetime
    ) -> Sequence[Game]:
        """The user's live games (joined, waiting or pending) that overlap the slot.

        The same rule as `ScheduleRepository.busy_user_ids`: back-to-back games do not
        overlap.
        """
        stmt = (
            select(Game)
            .join(Participation, Participation.game_id == Game.id)
            .where(
                Participation.user_id == user_id,
                Participation.status.in_(ACTIVE_STATUSES),
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at < ends_at,
                Game.ends_at > starts_at,
            )
            .order_by(Game.starts_at, Game.id)
        )
        return (await self._session.scalars(stmt)).all()

    async def has_waiting(self, game_id: int) -> bool:
        """Whether anyone is on the game's waitlist."""
        stmt = select(
            select(Participation.id)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.WAITLISTED,
            )
            .exists()
        )
        return bool(await self._session.scalar(stmt))

    async def lock_pending_larger_than(self, game_id: int, seats: int) -> Sequence[Participation]:
        """Requests waiting for the host that ask for more than `seats` seats, locked."""
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.PENDING,
                Participation.guest_count + 1 > seats,
            )
            .order_by(Participation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def game_ids_with_due_confirmations(self, now: datetime) -> list[int]:
        """Games with a brought-along player whose time to say yes is up."""
        stmt = (
            select(Participation.game_id)
            .where(
                Participation.confirm_by <= now,
                Participation.status.in_(ACTIVE_STATUSES),
            )
            .distinct()
            .order_by(Participation.game_id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def lock_due_confirmations(self, game_id: int, now: datetime) -> Sequence[Participation]:
        """Those players in one game, locked."""
        stmt = (
            select(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.confirm_by <= now,
                Participation.status.in_(ACTIVE_STATUSES),
            )
            .order_by(Participation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def user_ids_with_status(self, game_id: int, status: ParticipationStatus) -> list[int]:
        stmt = (
            select(Participation.user_id)
            .where(Participation.game_id == game_id, Participation.status == status)
            .order_by(Participation.id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def removed_among(self, game_id: int, user_ids: Collection[int]) -> set[int]:
        """Which of `user_ids` the host removed from the game, on this account or on an
        earlier (deleted) account of the same person."""
        people = same_person(select(User.id).where(User.id.in_(user_ids))).subquery()
        stmt = (
            select(people.c.owner_id)
            .join(Participation, Participation.user_id == people.c.member_id)
            .where(Participation.game_id == game_id, Participation.removed_at.is_not(None))
            .distinct()
        )
        return set((await self._session.scalars(stmt)).all())

    async def joined_blockers_of(
        self, game_id: int, user_ids: Collection[int]
    ) -> list[tuple[int, int]]:
        """(blocker, blocked) for seated players who have blocked any of `user_ids`,
        or an earlier account of the same person."""
        people = same_person(select(User.id).where(User.id.in_(user_ids))).subquery()
        stmt = (
            select(Participation.user_id, people.c.owner_id)
            .join(Block, Block.blocker_id == Participation.user_id)
            .join(people, people.c.member_id == Block.blocked_id)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.JOINED,
            )
            .distinct()
            .order_by(Participation.user_id, people.c.owner_id)
        )
        return [(blocker, blocked) for blocker, blocked in await self._session.execute(stmt)]

    async def get_many(self, ids: Collection[int]) -> Sequence[Participation]:
        """These rows with their users."""
        stmt = (
            select(Participation)
            .where(Participation.id.in_(ids))
            .options(joinedload(Participation.user))
            .execution_options(populate_existing=True)
        )
        return (await self._session.scalars(stmt)).all()

    async def of_user(
        self, user_id: int, *, now: datetime, upcoming: bool, limit: int, offset: int
    ) -> Sequence[tuple[Participation, Game]]:
        """A player's games, with their own row in each.

        Upcoming: games still to be played where the player holds a seat, waits for
        one or waits for the host. Cancelled games leave the list at once: the
        GAME_CANCELLED notification tells the player why. Soonest first. Past: games
        that ended with the player seated, latest first.
        """
        stmt = select(Participation, Game).join(Game, Game.id == Participation.game_id)
        stmt = stmt.where(Participation.user_id == user_id)
        if upcoming:
            stmt = stmt.where(
                Game.ends_at > now,
                Game.status.in_((GameStatus.OPEN, GameStatus.CONFIRMED)),
                Participation.status.in_(ACTIVE_STATUSES),
            ).order_by(Game.starts_at, Game.id)
        else:
            stmt = stmt.where(
                (Game.ends_at <= now) | (Game.status == GameStatus.FINISHED),
                Game.status != GameStatus.CANCELLED,
                Participation.status == ParticipationStatus.JOINED,
            ).order_by(Game.starts_at.desc(), Game.id.desc())
        stmt = stmt.options(
            joinedload(Game.sport),
            joinedload(Game.venue),
            joinedload(Game.host),
        )
        rows = await self._session.execute(stmt.limit(limit).offset(offset))
        return [(row.Participation, row.Game) for row in rows.unique()]

    async def waitlist_positions(
        self, numbers: Collection[tuple[int, int]]
    ) -> dict[tuple[int, int], int]:
        """Place in line of each (game id, waitlist number): 1 + the groups ahead of it.

        One query for any number of games: a group shares its number, so the place is
        the number's dense rank among the game's waiting rows.
        """
        if not numbers:
            return {}
        game_ids = {game_id for game_id, _ in numbers}
        ranked = (
            select(
                Participation.game_id,
                Participation.waitlist_no,
                func.dense_rank()
                .over(partition_by=Participation.game_id, order_by=Participation.waitlist_no)
                .label("position"),
            )
            .where(
                Participation.game_id.in_(game_ids),
                Participation.status == ParticipationStatus.WAITLISTED,
                Participation.waitlist_no.is_not(None),
            )
            .subquery()
        )
        stmt = (
            select(ranked.c.game_id, ranked.c.waitlist_no, ranked.c.position)
            .where(tuple_(ranked.c.game_id, ranked.c.waitlist_no).in_(list(numbers)))
            .distinct()
        )
        return {(g, no): pos for g, no, pos in (await self._session.execute(stmt)).all()}

    async def next_waitlist_no(self) -> int:
        return await self._session.scalar(WAITLIST_NO_SEQ.next_value())

    async def reject_pending(self, game_id: int) -> list[tuple[int, int]]:
        """Turn down every request still waiting for the host (the game is full).

        Returns (participation id, user id) of the requests turned down.
        """
        result = await self._session.execute(
            update(Participation)
            .where(
                Participation.game_id == game_id,
                Participation.status == ParticipationStatus.PENDING,
            )
            .values(status=ParticipationStatus.REJECTED)
            .returning(Participation.id, Participation.user_id)
            .execution_options(synchronize_session=False)
        )
        return [(pid, user_id) for pid, user_id in result]

    async def joined_in_games_starting(
        self, after: datetime, until: datetime
    ) -> list[tuple[int, int, int]]:
        """(participation id, user id, game id) of seats in live games starting in the window."""
        stmt = (
            select(Participation.id, Participation.user_id, Participation.game_id)
            .join(Game, Game.id == Participation.game_id)
            .where(
                Participation.status == ParticipationStatus.JOINED,
                Participation.checked_in_at.is_(None),
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at > after,
                Game.starts_at <= until,
            )
        )
        return [tuple(row) for row in await self._session.execute(stmt)]

    async def upcoming_game_ids_of(self, user_id: int, now: datetime) -> list[int]:
        """Live games that have not started where the user hosts, plays or waits.

        In id order, which is the order a caller locks them in.
        """
        playing = select(Participation.game_id).where(
            Participation.user_id == user_id, Participation.status.in_(ACTIVE_STATUSES)
        )
        stmt = (
            select(Game.id)
            .where(
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at > now,
                (Game.host_id == user_id) | Game.id.in_(playing),
            )
            .order_by(Game.id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def active_user_ids(self, game_ids: Collection[int]) -> dict[int, list[int]]:
        """Users joined, waiting or pending in each game, keyed by game id."""
        if not game_ids:
            return {}
        stmt = (
            select(Participation.game_id, Participation.user_id)
            .where(
                Participation.game_id.in_(game_ids),
                Participation.status.in_(ACTIVE_STATUSES),
            )
            .order_by(Participation.game_id, Participation.id)
        )
        users: dict[int, list[int]] = {game_id: [] for game_id in game_ids}
        for game_id, user_id in (await self._session.execute(stmt)).all():
            users[game_id].append(user_id)
        return users
