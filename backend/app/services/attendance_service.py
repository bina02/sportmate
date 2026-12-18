from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import InvalidTokenError, create_check_in_token, decode_check_in_token
from app.domain.attendance import (
    CHECK_IN_OPENS_BEFORE,
    DEFAULT_RADIUS_M,
    PEER_RELIEF_PERIOD,
    QR_TOKEN_LIFETIME,
    REVIEW_PERIOD,
    MonthRecord,
    PlayerRecord,
    allowed_radius_m,
    check_in_window,
    distance_m,
    judge,
    month_record,
)
from app.domain.enums import (
    Attendance,
    CheckInMethod,
    LeaveReason,
    NotificationKind,
    ParticipationStatus,
)
from app.domain.errors import GameNotFoundError
from app.domain.notifications import Notification
from app.domain.time import OKINAWA_TZ, start_of_day
from app.models import Game, Participation, User
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository


class AttendanceError(Exception):
    """A request that the check-in and attendance rules turn down."""


class NotPlayerError(AttendanceError):
    """Only players holding a seat in the game check in and review attendance."""


class CheckInClosedError(AttendanceError):
    pass


class OutOfRangeError(AttendanceError):
    def __init__(self, distance: float, allowed: float) -> None:
        super().__init__(distance, allowed)
        self.distance = distance
        self.allowed = allowed


class NoCoordinatesError(AttendanceError):
    """The game's venue has no coordinates on record yet."""


class InvalidCodeError(AttendanceError):
    pass


class RelatedPlayerError(AttendanceError):
    """Friends and people who applied together cannot check each other in."""


class NotCheckedInError(AttendanceError):
    pass


class ReviewClosedError(AttendanceError):
    pass


class TargetNotFoundError(AttendanceError):
    pass


class TargetCheckedInError(AttendanceError):
    pass


class SelfTargetError(AttendanceError):
    pass


class NotGameHostError(AttendanceError):
    """Only the host reports on guests."""


class NoGuestsError(AttendanceError):
    """The player holds no seat in the game, or brought no guests."""


@dataclass(frozen=True)
class Position:
    lat: float
    lng: float
    accuracy_m: float = 0.0


@dataclass(frozen=True)
class PlayerAttendance:
    participation: Participation
    # What the viewer has said about this player: True vouched, False disputed.
    my_answer: bool | None
    # Whether the viewer may vouch for or dispute this player now.
    can_answer: bool


@dataclass(frozen=True)
class AttendanceSheet:
    game: Game
    me: Participation
    players: Sequence[PlayerAttendance]


# Check-ins that prove the player themselves was at the venue.
_ON_SITE = (CheckInMethod.GPS, CheckInMethod.QR)


class AttendanceService:
    """Check-in, vouching for players who could not check in, and the final result."""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        friendships: FriendshipRepository,
        attendance: AttendanceRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._friendships = friendships
        self._attendance = attendance
        self._notifications = notifications

    async def check_in(
        self,
        game_id: int,
        user: User,
        *,
        position: Position | None = None,
        code: str | None = None,
        now: datetime | None = None,
    ) -> Participation:
        """Check in by position, or by scanning the code of a player who already has.

        The position is compared with the venue once and not stored. Checking in twice
        returns the first check-in.
        """
        now = now or datetime.now(UTC)
        game = await self._live_game(game_id)
        opens_at, closes_at = check_in_window(game.starts_at)
        if not opens_at <= now <= closes_at:
            raise CheckInClosedError(game_id)
        row = await self._seat(game_id, user.id, lock=True)
        if row.checked_in_at is not None:
            return row

        if position is not None:
            _ensure_in_range(game, position)
            row.check_in_method = CheckInMethod.GPS
        else:
            await self._ensure_code_from_unrelated_player(game_id, row, code or "")
            row.check_in_method = CheckInMethod.QR
        row.checked_in_at = now
        await self._session.commit()
        return row

    async def code(
        self, game_id: int, user: User, now: datetime | None = None
    ) -> tuple[str, datetime]:
        """A code for other players to scan, and when it stops working."""
        now = now or datetime.now(UTC)
        game = await self._live_game(game_id)
        if now > check_in_window(game.starts_at)[1]:
            raise CheckInClosedError(game_id)
        row = await self._seat(game_id, user.id)
        if row.checked_in_at is None:
            raise NotCheckedInError(game_id)
        expires_at = now + QR_TOKEN_LIFETIME
        return create_check_in_token(game_id, user.id, expires_at), expires_at

    async def leave_early(
        self, game_id: int, user: User, reason: LeaveReason, now: datetime | None = None
    ) -> None:
        """Note that a checked-in player had to go. They still count as attended."""
        now = now or datetime.now(UTC)
        game = await self._live_game(game_id)
        row = await self._seat(game_id, user.id, lock=True)
        if row.checked_in_at is None:
            raise NotCheckedInError(game_id)
        if not row.checked_in_at <= now <= game.ends_at:
            raise CheckInClosedError(game_id)
        row.left_early_at = now
        row.leave_reason = reason
        await self._session.commit()

    async def answer(
        self,
        game_id: int,
        user: User,
        target_id: int,
        *,
        attended: bool,
        now: datetime | None = None,
    ) -> None:
        """Vouch that a player who did not check in was there, or say they were not.

        Open from the start of the game until 24 hours after its end, to players who
        checked in themselves and have no relation to the player in question.
        """
        now = now or datetime.now(UTC)
        if target_id == user.id:
            raise SelfTargetError(game_id)
        game = await self._live_game(game_id)
        # One at a time per game, and never while the result is being made final.
        await self._games.lock(game_id)
        state = await self._games.seat_state(game_id)
        if state.status not in LIVE_GAME_STATUSES or not _review_open(game, now):
            raise ReviewClosedError(game_id)
        me = await self._seat(game_id, user.id)
        if me.check_in_method not in _ON_SITE:
            raise NotCheckedInError(game_id)
        target = (await self._participations.lock_for_users(game_id, [target_id])).get(target_id)
        if target is None or target.status != ParticipationStatus.JOINED:
            raise TargetNotFoundError(target_id)
        if target.checked_in_at is not None:
            raise TargetCheckedInError(target_id)
        if await self._related(me, target):
            raise RelatedPlayerError(target_id)
        await self._attendance.record(game_id, user.id, target_id, attended=attended)
        await self._session.commit()

    async def report_guests(
        self,
        game_id: int,
        host: User,
        target_id: int,
        *,
        came: bool,
        now: datetime | None = None,
    ) -> None:
        """The host says whether a player's guests came. They cannot check in themselves.

        Guests who did not come are counted against the player who brought them: when
        attendance is made final, that player is recorded as a no-show even if they
        came themselves. Open while the other players can vouch (from the start of the
        game until 24 hours after its end), and can be taken back until then.
        """
        now = now or datetime.now(UTC)
        game = await self._live_game(game_id)
        # The same lock as vouching and making attendance final.
        await self._games.lock(game_id)
        state = await self._games.seat_state(game_id)
        if state.host_id != host.id:
            raise NotGameHostError(game_id)
        if state.status not in LIVE_GAME_STATUSES or not _review_open(game, now):
            raise ReviewClosedError(game_id)
        target = (await self._participations.lock_for_users(game_id, [target_id])).get(target_id)
        if target is None or target.status != ParticipationStatus.JOINED or not target.guest_count:
            raise NoGuestsError(target_id)
        target.guests_no_show = not came
        await self._session.commit()

    async def month_record(self, user: User, now: datetime | None = None) -> MonthRecord:
        """The player's month in numbers (home screen), from the games they attended."""
        today = (now or datetime.now(UTC)).astimezone(OKINAWA_TZ).date()
        this_month = date(today.year, today.month, 1)
        last_month = (this_month - timedelta(days=1)).replace(day=1)
        next_month = (this_month + timedelta(days=32)).replace(day=1)
        played_this, played_last = await self._attendance.attended_between(
            user.id,
            [
                (start_of_day(this_month), start_of_day(next_month)),
                (start_of_day(last_month), start_of_day(this_month)),
            ],
        )
        weeks = await self._attendance.weeks_attended(user.id)
        return month_record(today, played_this, played_last, weeks)

    async def sheet(self, game_id: int, user: User, now: datetime | None = None) -> AttendanceSheet:
        """Who checked in, as the seated players of the game see it."""
        now = now or datetime.now(UTC)
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        rows = list(await self._participations.list_joined(game_id))
        me = next((row for row in rows if row.user_id == user.id), None)
        if me is None:
            raise NotPlayerError(game_id)
        answers = await self._attendance.given_by(game_id, user.id)
        friends = await self._friendships.friend_ids_among(user.id, [row.user_id for row in rows])
        may_review = (
            game.status in LIVE_GAME_STATUSES
            and _review_open(game, now)
            and me.check_in_method in _ON_SITE
        )
        players = [
            PlayerAttendance(
                participation=row,
                my_answer=answers.get(row.user_id),
                can_answer=may_review
                and row.id != me.id
                and row.checked_in_at is None
                and row.user_id not in friends
                and not _same_group(me, row),
            )
            for row in rows
        ]
        return AttendanceSheet(game=game, me=me, players=players)

    async def remind_check_in(self, now: datetime | None = None) -> None:
        """Tell seated players that check-in has opened. Run by the worker.

        Safe to run on every tick: the notification is named after the seat, so each
        player is told once per game.
        """
        now = now or datetime.now(UTC)
        seats = await self._participations.joined_in_games_starting(
            now, now + CHECK_IN_OPENS_BEFORE
        )
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.CHECK_IN_OPEN,
                game_id=game_id,
                dedupe_key=f"check-in-open:{participation_id}",
            )
            for participation_id, user_id, game_id in seats
        )
        await self._session.commit()

    async def finalize_due_games(self, now: datetime | None = None) -> list[int]:
        """Make attendance final for games whose review period is over. Run by the worker.

        Each game is finished in its own transaction and exactly once: the status
        change to FINISHED is the claim, so several workers do not judge a game twice.
        Returns the ids of the games finished by this call.
        """
        now = now or datetime.now(UTC)
        finished = []
        for game_id in await self._attendance.game_ids_to_judge(now - REVIEW_PERIOD):
            await self._games.lock(game_id)
            state = await self._games.seat_state(game_id)
            if await self._games.finish(game_id):
                await self._finalize(game_id, state.starts_at)
                finished.append(game_id)
            await self._session.commit()
        return finished

    async def _finalize(self, game_id: int, starts_at: datetime) -> None:
        rows = await self._participations.lock_joined(game_id)
        tallies = await self._attendance.tallies(game_id)
        absent = [row.user_id for row in rows if row.checked_in_at is None]
        reliefs = await self._attendance.peer_reliefs_since(absent, starts_at - PEER_RELIEF_PERIOD)
        records = {}
        for row in rows:
            vouches, disputes = tallies.get(row.user_id, (0, 0))
            records[row.id] = PlayerRecord(
                checked_in=row.checked_in_at is not None,
                vouches=vouches,
                disputes=disputes,
                reliefs_used=reliefs.get(row.user_id, 0),
            )
        results = judge(records)
        for row in rows:
            row.attendance, method = results[row.id]
            if method is not None:
                row.check_in_method = method
            # The player answers for the guests they brought.
            if row.guests_no_show and row.attendance == Attendance.ATTENDED:
                row.attendance = Attendance.NO_SHOW
        await self._notifications.enqueue(
            Notification(
                user_id=row.user_id,
                kind=NotificationKind.NO_SHOW_RECORDED,
                game_id=game_id,
                dedupe_key=f"no-show:{row.id}",
            )
            for row in rows
            if row.attendance == Attendance.NO_SHOW
        )

    async def _live_game(self, game_id: int) -> Game:
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        if game.status not in LIVE_GAME_STATUSES:
            raise CheckInClosedError(game_id)
        return game

    async def _seat(self, game_id: int, user_id: int, *, lock: bool = False) -> Participation:
        """The user's seat in the game, or NotPlayerError."""
        if lock:
            row = (await self._participations.lock_for_users(game_id, [user_id])).get(user_id)
        else:
            row = await self._participations.get_for_user(game_id, user_id)
        if row is None or row.status != ParticipationStatus.JOINED:
            raise NotPlayerError(game_id)
        return row

    async def _ensure_code_from_unrelated_player(
        self, game_id: int, row: Participation, code: str
    ) -> None:
        try:
            shown_by = decode_check_in_token(code, game_id)
        except InvalidTokenError:
            raise InvalidCodeError(game_id) from None
        other = await self._participations.get_for_user(game_id, shown_by)
        if (
            other is None
            or other.id == row.id
            or other.status != ParticipationStatus.JOINED
            or other.checked_in_at is None
        ):
            raise InvalidCodeError(game_id)
        if await self._related(row, other):
            raise RelatedPlayerError(shown_by)

    async def _related(self, a: Participation, b: Participation) -> bool:
        """Friends, or applied together: people who might cover for each other."""
        if _same_group(a, b):
            return True
        return bool(await self._friendships.friend_ids_among(a.user_id, [b.user_id]))


def _same_group(a: Participation, b: Participation) -> bool:
    return a.group_id is not None and a.group_id == b.group_id


def _review_open(game: Game, now: datetime) -> bool:
    return game.starts_at <= now <= game.ends_at + REVIEW_PERIOD


def _ensure_in_range(game: Game, position: Position) -> None:
    if game.venue is not None and game.venue.lat is not None and game.venue.lng is not None:
        lat, lng, radius = game.venue.lat, game.venue.lng, game.venue.check_in_radius
    elif game.location_lat is not None and game.location_lng is not None:
        lat, lng, radius = game.location_lat, game.location_lng, DEFAULT_RADIUS_M
    else:
        raise NoCoordinatesError(game.id)
    distance = distance_m(position.lat, position.lng, float(lat), float(lng))
    allowed = allowed_radius_m(radius, position.accuracy_m)
    if distance > allowed:
        raise OutOfRangeError(distance, allowed)
