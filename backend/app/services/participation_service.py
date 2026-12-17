from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.abuse import MAX_COMPANIONS, confirm_deadline
from app.domain.attendance import BLOCK_WAIVER_LIMIT, BLOCK_WAIVER_PERIOD, LATE_CANCEL_WITHIN
from app.domain.capacity import CapacityGuard
from app.domain.enums import (
    Attendance,
    CancelReason,
    GameStatus,
    JoinPolicy,
    NotificationKind,
    ParticipationStatus,
    SeatOfferStatus,
)
from app.domain.notifications import Notification
from app.models import Game, Participation, User
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.game_service import GameNotFoundError, ScheduleConflictError
from app.services.waitlist_service import (
    SeatHandover,
    booking_needed,
    game_confirmed,
    warn_blockers,
)

__all__ = ["MAX_COMPANIONS", "ParticipationService"]


class ParticipationError(Exception):
    """A request that the participation rules turn down."""


class GameClosedError(ParticipationError):
    """The game was cancelled, has finished or has already started."""


class AlreadyAppliedError(ParticipationError):
    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class NotFriendsError(ParticipationError):
    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class InvalidCompanionsError(ParticipationError):
    pass


class NotParticipatingError(ParticipationError):
    pass


class GroupTooLargeError(ParticipationError):
    """The group is larger than this game takes in one application."""

    def __init__(self, limit: int) -> None:
        super().__init__(limit)
        self.limit = limit


class JoinNotAllowedError(ParticipationError):
    """The host has taken these players out of the game, or does not want them in it.

    Which of the two is not said, so a blocked player cannot tell that they were blocked.
    """

    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class NoInvitationError(ParticipationError):
    """Nothing is waiting for this player's yes."""


class InvitationExpiredError(ParticipationError):
    pass


class CannotRemoveError(ParticipationError):
    """The host cannot take themselves out, and nobody can be taken out of a pending request."""


class HostCannotLeaveError(ParticipationError):
    pass


class NotHostError(ParticipationError):
    pass


class RequestNotFoundError(ParticipationError):
    pass


class NotPendingError(ParticipationError):
    pass


class GameFullError(ParticipationError):
    pass


class NoSeatOfferError(ParticipationError):
    """No seat is being held for this player."""


class SeatOfferExpiredError(ParticipationError):
    pass


# Pending requests and waiting players the host gets per roster request, at most.
ROSTER_PAGE_DEFAULT = 50
ROSTER_PAGE_MAX = 200


@dataclass
class Roster:
    """Some participations of a game, with their place in line and held seats."""

    game: Game
    participations: Sequence[Participation]
    # Seats being held for waiting players: participation id -> time to accept by.
    offers: dict[int, datetime] = field(default_factory=dict)
    # Participation id -> place in line (1 = next). A group shares one place.
    waitlist_positions: dict[int, int] = field(default_factory=dict)


@dataclass
class RosterView:
    """Who is in a game, as one viewer sees it.

    The seated players come in full (there are at most `capacity` of them). Pending
    requests and the waitlist are counted; the host also gets one page of each.
    """

    game: Game
    # Host first, then in order of joining.
    joined: list[Participation]
    pending_count: int
    waitlist_count: int
    # Host only: a page of each, the waitlist in line order.
    pending: list[Participation] | None
    waitlist: list[Participation] | None
    me: Participation | None
    my_group: list[Participation]
    offers: dict[int, datetime]
    waitlist_positions: dict[int, int]


@dataclass(frozen=True)
class MyGame:
    game: Game
    participation: Participation
    waitlist_position: int | None
    offer_expires_at: datetime | None
    # Requests waiting for the host's answer; 0 in games the player does not host.
    pending_count: int = 0


class ParticipationService:
    """Join, cancel and the host's answer to requests.

    Seats are only ever taken through the `CapacityGuard`, inside the same transaction
    as the participation rows, so a failure anywhere gives the seats back.
    """

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        friendships: FriendshipRepository,
        schedules: ScheduleRepository,
        offers: SeatOfferRepository,
        notifications: NotificationRepository,
        attendance: AttendanceRepository,
        transfers: HostTransferRepository,
        blocks: BlockRepository,
        guard: CapacityGuard,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._friendships = friendships
        self._schedules = schedules
        self._offers = offers
        self._notifications = notifications
        self._attendance = attendance
        self._transfers = transfers
        self._blocks = blocks
        self._guard = guard
        self._handover = SeatHandover(games, participations, offers, notifications, guard)

    async def join(self, game_id: int, user: User, companion_ids: Sequence[int] = ()) -> Roster:
        """Apply for the game, alone or with up to three friends. Returns the new entries.

        Free games: everyone gets a seat if the group fits, otherwise the whole group
        takes one place on the waitlist. Approval games: the request waits for the
        host and takes no seat until it is approved. Nobody in the request may have
        another live game at an overlapping time, whatever their status there.
        """
        # A place in line is drawn on arrival, before waiting for any lock, so the
        # waitlist follows the order in which requests reached the server.
        waitlist_no = await self._participations.next_waitlist_no()
        game = await self._open_game(game_id)
        member_ids = [user.id, *dict.fromkeys(companion_ids)]
        if user.id in companion_ids or len(member_ids) - 1 > MAX_COMPANIONS:
            raise InvalidCompanionsError("companions must be up to three other users")
        if len(member_ids) > game.max_group_size:
            raise GroupTooLargeError(game.max_group_size)
        # Players the host has blocked stay out of the host's games, as applicants or
        # as someone's companion.
        unwelcome = await self._blocks.blocked_among(game.host_id, member_ids)
        if unwelcome:
            raise JoinNotAllowedError([uid for uid in member_ids if uid in unwelcome])
        if companion_ids:
            friends = await self._friendships.friend_ids_among(user.id, companion_ids)
            not_friends = [uid for uid in member_ids[1:] if uid not in friends]
            if not_friends:
                raise NotFriendsError(not_friends)

        # Users, then the game's seat lock, then rows in this game: the same order on
        # every path. The seat lock is shared: applications do not wait for each
        # other, only for a seat that is being handed to the waitlist right now.
        await self._schedules.lock(member_ids)
        await self._games.lock_seats(game_id, exclusive=False)
        existing = await self._participations.lock_for_users(game_id, member_ids)
        # Removed by the host: on this account, or on a deleted one of the same person.
        removed = await self._participations.removed_among(game_id, member_ids)
        if removed:
            raise JoinNotAllowedError([uid for uid in member_ids if uid in removed])
        # Cancelled rows are reused; anything else (joined, waiting, rejected) blocks.
        taken = [uid for uid, row in existing.items() if row.status != _CANCELLED]
        if taken:
            raise AlreadyAppliedError(taken)
        busy = await self._schedules.busy_user_ids(
            member_ids, game.starts_at, game.ends_at, exclude_game_id=game_id
        )
        if busy:
            raise ScheduleConflictError([uid for uid in member_ids if uid in busy])

        group_id = uuid4() if len(member_ids) > 1 else None
        rows = [self._fresh_row(existing.get(uid), game_id, uid, group_id) for uid in member_ids]
        # Friends brought along hold their place until they say yes (`confirm`).
        deadline = confirm_deadline(datetime.now(UTC), game.starts_at)
        for row in rows[1:]:
            row.invited_by_id = user.id
            row.confirm_by = deadline
        try:
            # Insert before taking seats: a duplicate request fails here, and its
            # rollback leaves the seat count untouched.
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise AlreadyAppliedError(member_ids) from None

        if game.join_policy == JoinPolicy.APPROVAL and game.remaining >= len(rows):
            self._set_status(rows, ParticipationStatus.PENDING)
        elif game.join_policy == JoinPolicy.FREE and await self._guard.try_reserve(
            game_id, len(rows)
        ):
            self._set_status(rows, ParticipationStatus.JOINED)
            await self._after_seats_taken(game_id, member_ids)
        else:
            # No seat: either the game is full, or it was cancelled since we read it.
            await self._open_game(game_id)
            self._set_status(rows, ParticipationStatus.WAITLISTED, waitlist_no)

        # Read the answer before committing: the request keeps its one database
        # connection from start to finish instead of queueing for a second one.
        await self._session.flush()
        await self._notify_application(game, user, rows, waitlist_no)
        entries = await self._entries(game, [row.id for row in rows])
        await self._session.commit()
        return entries

    async def cancel(self, game_id: int, user: User) -> None:
        """Leave the game, the waitlist, a held seat or a pending request.

        Companions stay in. A seat given up here goes to the waitlist in the same
        transaction; see `SeatHandover`. Giving up a seat within three hours of the
        start is recorded as a late cancellation, except for a player who was brought
        along and is saying no to it: they never agreed to come.
        """
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        # Exclusive, and before any row lock: nobody is seated or waitlisted while
        # this seat changes hands.
        await self._games.lock_seats(game_id, exclusive=True)
        row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
        if row is None or not row.is_active:
            raise NotParticipatingError(game_id)
        # Read again under the row lock: the game may just have been handed to this
        # player, and that holds the same lock.
        if (await self._games.seat_state(game_id)).host_id == user.id:
            raise HostCannotLeaveError(game_id)
        _ensure_not_closed(game)

        if row.status == ParticipationStatus.JOINED and row.confirm_by is None:
            await self._record_late_cancel(game, row)
        # Saying no to a friend's invitation is not a late cancellation: the player
        # never agreed to come.
        inviter = row.invited_by_id if row.awaiting_confirmation else None
        freed = await self._vacate(game_id, row)
        if inviter is not None:
            await self._notify_companion_left(game_id, row, inviter, "DECLINED")
        if freed:
            await self._session.flush()
            await self._handover.pass_on(game_id, freed)
        await self._session.commit()

    async def leave_all_upcoming(self, user: User, now: datetime | None = None) -> list[int]:
        """Take a user who is deleting their account out of every game that is still to come.

        Seats they held go to the waitlist as with `cancel`, but no late cancellation
        is recorded: there is no account left to record it on. Games they host are
        called off (HOST_WITHDREW) and everyone in them is told. Returns the ids of the
        games called off. Does not commit: the caller deletes the account in the same
        transaction, so either all of it happens or none of it does.

        The caller holds the user's row lock, so no application can add them to a game
        while this runs. Seat locks are then taken one game at a time in id order,
        after the user lock as on every other path, and each is held to the commit.
        """
        now = now or datetime.now(UTC)
        called_off: list[int] = []
        for game_id in await self._participations.upcoming_game_ids_of(user.id, now):
            await self._games.lock_seats(game_id, exclusive=True)
            state = await self._games.seat_state(game_id)
            if state is None or state.status not in (GameStatus.OPEN, GameStatus.CONFIRMED):
                continue
            if state.host_id == user.id:
                if await self._games.cancel(game_id, CancelReason.HOST_WITHDREW):
                    await self._transfers.cancel_pending(game_id, now)
                    called_off.append(game_id)
                continue
            row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
            if row is None or not row.is_active:
                continue
            inviter = row.invited_by_id if row.awaiting_confirmation else None
            freed = await self._vacate(game_id, row)
            if inviter is not None:
                await self._notify_companion_left(game_id, row, inviter, "DECLINED")
            if freed:
                await self._session.flush()
                await self._handover.pass_on(game_id, freed, now)

        recipients = await self._participations.active_user_ids(called_off)
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.GAME_CANCELLED,
                game_id=game_id,
                dedupe_key=f"game-cancelled:{game_id}:{user_id}",
                data={"reason": CancelReason.HOST_WITHDREW.value},
            )
            for game_id in called_off
            for user_id in recipients[game_id]
            if user_id != user.id
        )
        return called_off

    async def call_off(self, game_id: int, host: User, note: str | None = None) -> None:
        """The host cancels their own game before it starts.

        Everyone in it, waiting for a seat or for the host's answer is told
        (GAME_CANCELLED, HOST_CANCELLED) with the host's note. Players are never charged
        for it. Calling it off within three hours of the start is recorded on the host
        as a late cancellation, the same rule as a player giving up a seat. An open
        request to hand the game over is closed.
        """
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        # Same order as leaving and accepting a hand-over: seat lock, participation row,
        # then the game row. Reading host_id under the game lock means a hand-over that
        # was accepted a moment ago is seen, and one accepted after this sees the game
        # cancelled.
        await self._games.lock_seats(game_id, exclusive=True)
        host_row = (await self._participations.lock_for_users(game_id, [host.id])).get(host.id)
        await self._games.lock(game_id)
        state = await self._games.seat_state(game_id)
        if state.host_id != host.id:
            raise NotHostError(game_id)
        now = datetime.now(UTC)
        if state.status not in (GameStatus.OPEN, GameStatus.CONFIRMED) or state.starts_at <= now:
            raise GameClosedError(game_id)
        note = (note or "").strip() or None
        if not await self._games.cancel(game_id, CancelReason.HOST_CANCELLED, note):
            raise GameClosedError(game_id)
        await self._transfers.cancel_pending(game_id, now)
        if (
            host_row is not None
            and host_row.status == ParticipationStatus.JOINED
            and state.starts_at - now <= LATE_CANCEL_WITHIN
        ):
            host_row.attendance = Attendance.LATE_CANCEL

        data = {"reason": CancelReason.HOST_CANCELLED.value}
        if note:
            data["note"] = note
        recipients = await self._participations.active_user_ids([game_id])
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.GAME_CANCELLED,
                game_id=game_id,
                dedupe_key=f"game-cancelled:{game_id}:{user_id}",
                data=data,
            )
            for user_id in recipients[game_id]
            if user_id != host.id
        )
        await self._session.commit()

    async def confirm(self, game_id: int, user: User) -> None:
        """Say yes to a friend who applied with this player. Their place stops being on hold.

        To say no, leave with `cancel`; no late cancellation is recorded for it.
        """
        await self._open_game(game_id)
        # Shared, like accepting a seat offer: cannot overlap with the invitation
        # running out and the place being given away.
        await self._games.lock_seats(game_id, exclusive=False)
        row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
        if row is None or not row.awaiting_confirmation:
            raise NoInvitationError(game_id)
        assert row.confirm_by is not None
        if row.confirm_by <= datetime.now(UTC):
            raise InvitationExpiredError(game_id)
        row.confirm_by = None
        await self._session.commit()

    async def remove(self, game_id: int, participation_id: int, host: User) -> None:
        """Host only: take a seated or waiting player out of the game.

        They cannot apply to this game again. Their seat goes to the waitlist like any
        other freed seat, and nothing is recorded against their attendance. Pending
        requests are answered with `reject` instead.
        """
        game = await self._open_game(game_id)
        await self._games.lock_seats(game_id, exclusive=True)
        row = await self._participations.lock(participation_id)
        if row is None or row.game_id != game_id or not row.is_active:
            raise RequestNotFoundError(participation_id)
        # Read under the lock: the game may have just been handed to someone else.
        host_id = (await self._games.seat_state(game_id)).host_id
        if host_id != host.id:
            raise NotHostError(game_id)
        if row.user_id == host_id or row.status == ParticipationStatus.PENDING:
            raise CannotRemoveError(participation_id)
        freed = await self._vacate(game_id, row)
        row.status = ParticipationStatus.REJECTED
        row.removed_at = datetime.now(UTC)
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=row.user_id,
                    kind=NotificationKind.REMOVED_BY_HOST,
                    game_id=game.id,
                    dedupe_key=f"removed-by-host:{row.id}",
                )
            ]
        )
        if freed:
            await self._session.flush()
            await self._handover.pass_on(game_id, freed)
        await self._session.commit()

    async def expire_invitations(self, now: datetime | None = None) -> int:
        """Free the places of brought-along players who did not say yes in time.

        Run by the worker. Each game in its own transaction under its exclusive seat
        lock, like an ordinary cancellation. Returns how many places were freed.
        """
        now = now or datetime.now(UTC)
        expired = 0
        for game_id in await self._participations.game_ids_with_due_confirmations(now):
            await self._games.lock_seats(game_id, exclusive=True)
            freed = 0
            for row in await self._participations.lock_due_confirmations(game_id, now):
                inviter = row.invited_by_id
                freed += await self._vacate(game_id, row)
                if inviter is not None:
                    await self._notify_companion_left(game_id, row, inviter, "EXPIRED")
                expired += 1
            if freed:
                await self._session.flush()
                await self._handover.pass_on(game_id, freed, now)
            await self._session.commit()
        return expired

    async def accept_offer(self, game_id: int, user: User) -> None:
        """Take the seat being held for the player. It is already counted as theirs."""
        await self._open_game(game_id)
        # Shared: accepting cannot overlap with the offer being expired and passed on.
        await self._games.lock_seats(game_id, exclusive=False)
        row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
        offer = None
        if row is not None and row.status == ParticipationStatus.WAITLISTED:
            offer = await self._offers.lock_open(row.id)
        if row is None or offer is None:
            raise NoSeatOfferError(game_id)
        if offer.expires_at <= datetime.now(UTC):
            raise SeatOfferExpiredError(game_id)
        offer.status = SeatOfferStatus.ACCEPTED
        row.status = ParticipationStatus.JOINED
        row.waitlist_no = None
        row.attendance = None  # seated again: a late cancellation from before is lifted
        await self._session.flush()
        await warn_blockers(self._participations, self._notifications, game_id, [user.id])
        await self._session.commit()

    async def approve(self, game_id: int, participation_id: int, host: User) -> None:
        """Seat a pending or waitlisted request. A group is approved whole, or not at all."""
        game, members = await self._pending_request(game_id, participation_id, host)
        if not await self._guard.try_reserve(game_id, len(members)):
            await self._open_game(game_id)  # cancelled meanwhile -> GameClosedError
            raise GameFullError(game_id)
        self._set_status(members, ParticipationStatus.JOINED)
        await self._notify_answer(NotificationKind.REQUEST_APPROVED, game_id, members)
        await self._after_seats_taken(game_id, [row.user_id for row in members])
        await self._session.commit()

    async def reject(self, game_id: int, participation_id: int, host: User) -> None:
        _, members = await self._pending_request(game_id, participation_id, host)
        self._set_status(members, ParticipationStatus.REJECTED)
        await self._notify_answer(NotificationKind.REQUEST_REJECTED, game_id, members)
        await self._session.commit()

    async def roster(
        self,
        game_id: int,
        viewer: User | None,
        *,
        limit: int = ROSTER_PAGE_DEFAULT,
        offset: int = 0,
    ) -> RosterView:
        """The seated players, how many wait, and the viewer's own entry.

        A popular game can have hundreds of waiting players, so only the host gets the
        pending requests and the waitlist, one page (`limit`, `offset`) of each.
        """
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        joined = sorted(
            await self._participations.list_joined(game_id),
            key=lambda p: p.user_id != game.host_id,
        )
        counts = await self._participations.count_by_status(game_id)
        pending = waitlist = None
        if viewer is not None and viewer.id == game.host_id:
            page = {"limit": limit, "offset": offset}
            pending = list(
                await self._participations.list_with_status(
                    game_id, ParticipationStatus.PENDING, **page
                )
            )
            waitlist = list(
                await self._participations.list_with_status(
                    game_id, ParticipationStatus.WAITLISTED, **page
                )
            )
        me = None
        my_group: list[Participation] = []
        if viewer is not None:
            me = next((p for p in joined if p.user_id == viewer.id), None)
            if me is None:
                me = await self._participations.active_of_user(game_id, viewer.id)
            if me is not None and me.group_id is not None:
                my_group = list(await self._participations.active_in_group(game_id, me.group_id))
        return RosterView(
            game=game,
            joined=joined,
            pending_count=counts.get(ParticipationStatus.PENDING, 0),
            waitlist_count=counts.get(ParticipationStatus.WAITLISTED, 0),
            pending=pending,
            waitlist=waitlist,
            me=me,
            my_group=my_group,
            offers=await self._offers.open_for_game(game_id),
            waitlist_positions=await self._positions(
                [*(waitlist or []), *([me] if me else []), *my_group]
            ),
        )

    async def games_of(
        self, user: User, *, upcoming: bool, limit: int, offset: int
    ) -> list["MyGame"]:
        """The player's own games for the "my games" list, with their status in each."""
        rows = await self._participations.of_user(
            user.id, now=datetime.now(UTC), upcoming=upcoming, limit=limit, offset=offset
        )
        offers = await self._offers.open_for([row.id for row, _ in rows])
        positions = await self._positions([row for row, _ in rows])
        pending = await self._participations.pending_counts(
            [game.id for _, game in rows if game.host_id == user.id]
        )
        return [
            MyGame(
                game,
                row,
                positions.get(row.id),
                offers.get(row.id),
                pending.get(game.id, 0) if game.host_id == user.id else 0,
            )
            for row, game in rows
        ]

    async def _entries(self, game: Game, participation_ids: Sequence[int]) -> Roster:
        """Just these participations, with their place in line.

        The answer to an application. It does not load the rest of the roster, which
        on a popular game is hundreds of waiting players per request.
        """
        rows = await self._participations.get_many(participation_ids)
        # In the order of the request: the applicant first, then their companions.
        rows = sorted(rows, key=lambda row: participation_ids.index(row.id))
        return Roster(game, rows, waitlist_positions=await self._positions(rows))

    async def _positions(self, rows: Sequence[Participation]) -> dict[int, int]:
        """Place in line of each waiting row (participation id -> place), in one query."""
        waiting = [
            row
            for row in rows
            if row.status == ParticipationStatus.WAITLISTED and row.waitlist_no is not None
        ]
        places = await self._participations.waitlist_positions(
            {(row.game_id, row.waitlist_no) for row in waiting}
        )
        # A row seated since it was read has no place any more.
        return {
            row.id: places[key]
            for row in waiting
            if (key := (row.game_id, row.waitlist_no)) in places
        }

    async def _open_game(self, game_id: int) -> Game:
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        _ensure_not_closed(game)
        return game

    async def _pending_request(
        self, game_id: int, participation_id: int, host: User
    ) -> tuple[Game, Sequence[Participation]]:
        game = await self._open_game(game_id)
        if game.host_id != host.id:
            raise NotHostError(game_id)
        # Shared seat lock first, like every request that takes seats: an answer never
        # overlaps with a seat of this game being freed.
        await self._games.lock_seats(game_id, exclusive=False)
        # The host's answers to one game run one at a time. An approval that fills the
        # game rejects every other pending request; without this, two approvals sent
        # at once each hold their own request and wait for the other's (a deadlock).
        await self._games.lock(game_id)
        row = await self._participations.lock(participation_id)
        if row is None or row.game_id != game_id:
            raise RequestNotFoundError(participation_id)
        # The waitlist of an approval game has no automatic order: when a seat frees
        # up, the host picks from it the same way they answer new requests.
        if row.status != ParticipationStatus.PENDING and not (
            row.status == ParticipationStatus.WAITLISTED and game.join_policy == JoinPolicy.APPROVAL
        ):
            raise NotPendingError(participation_id)
        if row.group_id is None:
            return game, [row]
        members = await self._participations.lock_group(game_id, row.group_id, row.status)
        return game, members

    async def _notify_application(
        self, game: Game, applicant: User, rows: Sequence[Participation], request_no: int
    ) -> None:
        """Tell the friends who were brought along, and the host when they must answer.

        `request_no` is the number the request drew on arrival; no other request has
        it, which makes it the event's name.
        """
        sender = {"user_id": applicant.id, "nickname": applicant.nickname}
        events = [
            Notification(
                user_id=row.user_id,
                kind=NotificationKind.ADDED_BY_FRIEND,
                game_id=game.id,
                dedupe_key=f"added-by-friend:{request_no}:{row.user_id}",
                data=sender | {"status": row.status.value, "confirm_by": _iso(row.confirm_by)},
            )
            for row in rows
            if row.user_id != applicant.id
        ]
        if rows[0].status == ParticipationStatus.PENDING:
            events.append(
                Notification(
                    user_id=game.host_id,
                    kind=NotificationKind.JOIN_REQUESTED,
                    game_id=game.id,
                    # One per applicant, game and day: applying, cancelling and
                    # applying again does not ring the host's phone each time.
                    dedupe_key=(
                        f"join-requested:{game.id}:{applicant.id}:"
                        f"{datetime.now(UTC).date().isoformat()}"
                    ),
                    data=sender | {"people": len(rows)},
                )
            )
        await self._notifications.enqueue(events)

    async def _notify_answer(
        self, kind: NotificationKind, game_id: int, members: Sequence[Participation]
    ) -> None:
        await self._notifications.enqueue(
            Notification(
                user_id=row.user_id,
                kind=kind,
                game_id=game_id,
                # `joined_at` is reset on every application, so applying again after
                # an answer is a new event.
                dedupe_key=f"{kind.value.lower()}:{row.id}:{int(row.joined_at.timestamp())}",
            )
            for row in members
        )

    async def _vacate(self, game_id: int, row: Participation) -> int:
        """Take the row out of the game. Returns the seats this frees (0 or 1).

        The caller holds the game's exclusive seat lock and the row's lock, and passes
        freed seats on with `SeatHandover` before committing.
        """
        freed = 0
        if row.status == ParticipationStatus.JOINED:
            freed = 1
            # A game cannot be handed to someone who is no longer in it.
            await self._transfers.cancel_pending_to(game_id, row.user_id, datetime.now(UTC))
        elif row.status == ParticipationStatus.WAITLISTED:
            offer = await self._offers.lock_open(row.id)
            if offer is not None:
                # Turning down a held seat: it moves on to the next in line.
                offer.status = SeatOfferStatus.DECLINED
                freed = 1
        row.status = _CANCELLED
        row.waitlist_no = None
        row.confirm_by = None
        return freed

    async def _notify_companion_left(
        self, game_id: int, row: Participation, inviter_id: int, reason: str
    ) -> None:
        """Tell whoever brought the player along that they will not be coming."""
        player = await self._session.get(User, row.user_id)
        assert player is not None
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=inviter_id,
                    kind=NotificationKind.COMPANION_DECLINED,
                    game_id=game_id,
                    dedupe_key=f"companion-declined:{row.id}:{int(row.joined_at.timestamp())}",
                    data={
                        "user_id": row.user_id,
                        "nickname": player.nickname,
                        "reason": reason,
                    },
                )
            ]
        )

    async def _record_late_cancel(self, game: Game, row: Participation) -> None:
        now = datetime.now(UTC)
        if game.starts_at - now > LATE_CANCEL_WITHIN:
            return
        # A player who was here first may leave without a record when someone they
        # blocked is seated afterwards. Limited, so it is not a way around the rule.
        if await self._attendance.blocked_user_seated_after(row.user_id, game.id) and (
            await self._attendance.block_waivers_since(row.user_id, now - BLOCK_WAIVER_PERIOD)
            < BLOCK_WAIVER_LIMIT
        ):
            row.late_cancel_waived = True
        else:
            row.attendance = Attendance.LATE_CANCEL

    async def _after_seats_taken(self, game_id: int, seated_user_ids: Sequence[int]) -> None:
        await self._session.flush()
        await warn_blockers(self._participations, self._notifications, game_id, seated_user_ids)
        if await self._games.confirm_if_full(game_id):
            # No seat left to approve them into.
            turned_down = await self._participations.reject_pending(game_id)
            await self._notifications.enqueue(
                Notification(
                    user_id=user_id,
                    kind=NotificationKind.REQUEST_REJECTED,
                    game_id=game_id,
                    dedupe_key=f"request-rejected:{participation_id}:full",
                    data={"reason": "GAME_FULL"},
                )
                for participation_id, user_id in turned_down
            )
            await self._notifications.enqueue(
                game_confirmed(
                    game_id,
                    await self._participations.user_ids_with_status(
                        game_id, ParticipationStatus.JOINED
                    ),
                )
            )
            await self._notifications.enqueue(await booking_needed(self._games, game_id))

    def _fresh_row(
        self, row: Participation | None, game_id: int, user_id: int, group_id: UUID | None
    ) -> Participation:
        """A new row, or the user's cancelled one reused (one row per user and game)."""
        if row is None:
            row = Participation(game_id=game_id, user_id=user_id)
            self._participations.add(row)
        row.group_id = group_id
        row.joined_at = datetime.now(UTC)
        row.invited_by_id = None
        row.confirm_by = None
        # Placeholder until the seat decision below, in the same transaction.
        row.status = ParticipationStatus.PENDING
        row.waitlist_no = None
        # A late cancellation stays while the player only waits (pending, waitlisted):
        # it is cleared when they hold a seat again (`_set_status`, `accept_offer`,
        # `SeatHandover`), and from then on they are judged on whether they show up.
        return row

    @staticmethod
    def _set_status(
        rows: Sequence[Participation], status: ParticipationStatus, waitlist_no: int | None = None
    ) -> None:
        for row in rows:
            row.status = status
            row.waitlist_no = waitlist_no
            if status == ParticipationStatus.JOINED:
                # Seated again after a late cancellation: judged on showing up now.
                row.attendance = None


_CANCELLED = ParticipationStatus.CANCELLED


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


def _ensure_not_closed(game: Game) -> None:
    if game.status not in (GameStatus.OPEN, GameStatus.CONFIRMED):
        raise GameClosedError(game.id)
    if game.starts_at <= datetime.now(UTC):
        raise GameClosedError(game.id)
