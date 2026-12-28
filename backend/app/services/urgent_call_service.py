from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import NotificationKind, ParticipationStatus, SeatOfferStatus
from app.domain.errors import (
    AlreadyAppliedError,
    GameNotFoundError,
    JoinNotAllowedError,
    NotHostError,
    ScheduleConflictError,
)
from app.domain.notifications import Notification
from app.domain.urgent_call import (
    ARRIVAL_TIME,
    MAX_CALLS_PER_GAME,
    MAX_NEARBY_RECIPIENTS,
    MAX_SEATS_PER_CALL,
    SeatOnTheDay,
    call_window,
    vacancies,
)
from app.models import Game, Participation, UrgentCall, User
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.block_repository import BlockRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.repositories.urgent_call_repository import UrgentCallRepository
from app.services.waitlist_service import warn_blockers


class UrgentCallError(Exception):
    """A request that the rules for calling substitutes turn down."""


class CallWindowClosedError(UrgentCallError):
    """The game has not started, is nearly over, or is not on."""


class CallAlreadyOpenError(UrgentCallError):
    pass


class TooManyCallsError(UrgentCallError):
    pass


class NoVacancyError(UrgentCallError):
    """The call asks for more players than the game is short of."""

    def __init__(self, vacancies: int) -> None:
        super().__init__(vacancies)
        self.vacancies = vacancies


class NoOpenCallError(UrgentCallError):
    pass


class CallFilledError(UrgentCallError):
    """Someone else was faster."""


@dataclass(frozen=True)
class UrgentCallView:
    game: Game
    # The most recent call; None when the host never opened one.
    call: UrgentCall | None
    is_open: bool
    # The viewer may take a seat from the open call right now.
    can_accept: bool
    # For the host: how many players the game is short of, and whether a call for
    # them can be opened now. Zero and False for everyone else.
    vacancies: int
    can_open: bool
    calls_left: int


class UrgentCallService:
    """The host's call for substitutes during a game, and taking a seat from it.

    A substitute's seat is counted in the call (`urgent_calls.filled`), not in
    `games.current_count`: the player being replaced keeps their own entry and
    result, so the game's seat count and its waitlist are left as they were.
    """

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        schedules: ScheduleRepository,
        blocks: BlockRepository,
        calls: UrgentCallRepository,
        offers: SeatOfferRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._schedules = schedules
        self._blocks = blocks
        self._calls = calls
        self._offers = offers
        self._notifications = notifications

    async def view(
        self, game_id: int, viewer: User | None, now: datetime | None = None
    ) -> UrgentCallView:
        now = now or datetime.now(UTC)
        game = await self._game(game_id)
        call = await self._calls.latest(game_id)
        is_open = call is not None and call.is_open(now) and _in_window(game, now)
        is_host = viewer is not None and viewer.id == game.host_id
        short, can_open, calls_left = 0, False, 0
        if is_host:
            calls_left = max(0, MAX_CALLS_PER_GAME - await self._calls.count(game_id))
            if _in_window(game, now):
                short = await self._vacancies(game, now)
                can_open = not is_open and short > 0 and calls_left > 0
        can_accept = False
        if is_open and viewer is not None and not is_host:
            row = await self._participations.get_for_user(game_id, viewer.id)
            can_accept = row is None or row.status in _MAY_STEP_IN
        return UrgentCallView(
            game=game,
            call=call,
            is_open=is_open,
            can_accept=can_accept,
            vacancies=short,
            can_open=can_open,
            calls_left=calls_left,
        )

    async def open(
        self, game_id: int, host: User, seats: int, now: datetime | None = None
    ) -> UrgentCall:
        """Host only: ask for `seats` substitutes, and tell the people who could come.

        From the start of the game until 15 minutes before its end, for at most as
        many players as the game is short of. One call at a time.
        """
        now = now or datetime.now(UTC)
        game = await self._game(game_id)
        # The host's changes to one game run one at a time (two taps open one call).
        await self._games.lock(game_id)
        state = await self._games.seat_state(game_id)
        if state.host_id != host.id:
            raise NotHostError(game_id)
        if state.status not in LIVE_GAME_STATUSES or not _in_window(game, now):
            raise CallWindowClosedError(game_id)
        latest = await self._calls.latest(game_id)
        if latest is not None and latest.is_open(now):
            raise CallAlreadyOpenError(game_id)
        if await self._calls.count(game_id) >= MAX_CALLS_PER_GAME:
            raise TooManyCallsError(game_id)
        short = await self._vacancies(game, now)
        if seats > min(short, MAX_SEATS_PER_CALL):
            raise NoVacancyError(short)

        # A call that ran out of time is still OPEN in the table; close it so that
        # the game has one open call at most.
        await self._calls.close_open(game_id)
        call = UrgentCall(
            game_id=game_id,
            opened_by_id=host.id,
            seats=seats,
            closes_at=call_window(game.starts_at, game.ends_at)[1],
        )
        self._calls.add(call)
        await self._session.flush()
        await self._notify_candidates(game, call)
        await self._session.commit()
        return call

    async def close(self, game_id: int, host: User) -> None:
        """Host only: stop taking substitutes. Those who already accepted stay."""
        await self._game(game_id)
        await self._games.lock(game_id)
        if (await self._games.seat_state(game_id)).host_id != host.id:
            raise NotHostError(game_id)
        if not await self._calls.close_open(game_id):
            raise NoOpenCallError(game_id)
        await self._session.commit()

    async def accept(self, game_id: int, user: User, now: datetime | None = None) -> Participation:
        """Take a seat from the game's open call. Whoever asks first gets it.

        The player is seated at once and checks in when they arrive; a substitute can
        check in until the game ends. Accepting and not coming is a no-show like any
        other. The same rules as applying keep people out: the host's blocks, having
        been taken out of this game, and another game at the same time.
        """
        now = now or datetime.now(UTC)
        game = await self._game(game_id)
        if game.status not in LIVE_GAME_STATUSES or not _in_window(game, now):
            raise NoOpenCallError(game_id)
        call = await self._calls.latest(game_id)
        if call is None or not call.is_open(now):
            raise NoOpenCallError(game_id)
        if user.id == game.host_id:
            raise AlreadyAppliedError([user.id])
        if await self._blocks.blocked_among(game.host_id, [user.id]):
            raise JoinNotAllowedError([user.id])

        # The same order as applying: the user, the game's seat lock, the user's row.
        await self._schedules.lock([user.id])
        await self._games.lock_seats(game_id, exclusive=False)
        row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
        if await self._participations.removed_among(game_id, [user.id]):
            raise JoinNotAllowedError([user.id])
        if row is not None and row.status not in _MAY_STEP_IN:
            if row.status == ParticipationStatus.JOINED:
                raise AlreadyAppliedError([user.id])
            raise JoinNotAllowedError([user.id])
        if await self._schedules.busy_user_ids(
            [user.id], game.starts_at, game.ends_at, exclude_game_id=game_id
        ):
            raise ScheduleConflictError([user.id])

        if row is None:
            row = Participation(game_id=game_id, user_id=user.id)
            self._participations.add(row)
        elif row.status == ParticipationStatus.WAITLISTED:
            # A seat held for them ran out at the start and the worker has not closed
            # it yet. Close it here, or the worker would take this player out again.
            offer = await self._offers.lock_open(row.id)
            if offer is not None:
                offer.status = SeatOfferStatus.EXPIRED
        row.status = ParticipationStatus.JOINED
        row.urgent_call_id = call.id
        row.joined_at = now
        row.group_id = None
        row.waitlist_no = None
        row.guest_count = 0
        row.guests_no_show = False
        row.invited_by_id = None
        row.confirm_by = None
        # Seated: judged on whether they show up, like anyone else.
        row.attendance = None
        try:
            # Insert before taking the seat: a double tap fails here.
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise AlreadyAppliedError([user.id]) from None
        if not await self._calls.take_seat(call.id, now):
            await self._session.rollback()
            raise CallFilledError(game_id)

        await self._notifications.enqueue(
            [
                Notification(
                    user_id=game.host_id,
                    kind=NotificationKind.URGENT_CALL_ACCEPTED,
                    game_id=game_id,
                    dedupe_key=f"urgent-call-accepted:{call.id}:{user.id}",
                    data={"user_id": user.id, "nickname": user.nickname},
                )
            ]
        )
        await warn_blockers(self._participations, self._notifications, game_id, [user.id])
        await self._session.commit()
        return row

    async def _game(self, game_id: int) -> Game:
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        return game

    async def _vacancies(self, game: Game, now: datetime) -> int:
        rows = await self._participations.list_joined(game.id)
        return vacancies(
            game.capacity,
            (
                SeatOnTheDay(
                    # Guests the host reported absent are places to fill as well.
                    seats=1 if row.guests_no_show else row.seats,
                    checked_in=row.checked_in_at is not None,
                    left_early=row.left_early_at is not None,
                    on_the_way=row.is_substitute
                    and row.checked_in_at is None
                    and now < row.joined_at + ARRIVAL_TIME,
                )
                for row in rows
            ),
        )

    async def _notify_candidates(self, game: Game, call: UrgentCall) -> None:
        """Tell the people who wanted into this game first, then players nearby.

        Named after the game, not the call: a second call does not ring a phone that
        the first one already rang.
        """
        user_ids = await self._calls.waiting_user_ids(game.id)
        user_ids += await self._calls.nearby_player_ids(game, MAX_NEARBY_RECIPIENTS)
        data = {
            # Not everyone told plays this sport: the message names it.
            "sport": game.sport.name,
            "seats": call.seats,
            "expires_at": call.closes_at.isoformat(),
            "ends_at": game.ends_at.isoformat(),
        }
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.URGENT_CALL,
                game_id=game.id,
                dedupe_key=f"urgent-call:{game.id}:{user_id}",
                data=data,
            )
            for user_id in dict.fromkeys(user_ids)
        )


# Entries that may be turned into a substitute's seat: people who wanted in and were
# still waiting, and people who left before the start.
_MAY_STEP_IN = (
    ParticipationStatus.WAITLISTED,
    ParticipationStatus.PENDING,
    ParticipationStatus.CANCELLED,
)


def _in_window(game: Game, now: datetime) -> bool:
    opens_at, closes_at = call_window(game.starts_at, game.ends_at)
    return opens_at <= now < closes_at
