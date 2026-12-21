"""Giving places back: leaving a game, being taken out of it, or the game being called off.

Every path here frees seats the same way: under the game's exclusive seat lock, the
row is taken out (`_vacate`) and the freed seats go to the waitlist through
`SeatHandover` in the same transaction. Taking places is `ParticipationService`.
"""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.abuse import host_guest_limit
from app.domain.attendance import BLOCK_WAIVER_LIMIT, BLOCK_WAIVER_PERIOD, LATE_CANCEL_WITHIN
from app.domain.capacity import CapacityGuard
from app.domain.enums import (
    Attendance,
    CancelReason,
    GameStatus,
    NotificationKind,
    ParticipationStatus,
    SeatOfferStatus,
)
from app.domain.errors import (
    CannotRemoveError,
    GameClosedError,
    GameFullError,
    GameNotFoundError,
    GroupTooLargeError,
    GuestsNotReducedError,
    GuestsNotSeatedError,
    HostCannotLeaveError,
    NotHostError,
    NotParticipatingError,
    RequestNotFoundError,
)
from app.domain.notifications import Notification
from app.models import Game, Participation, User
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.repositories.user_repository import UserRepository
from app.services.participation_service import ensure_not_closed, open_game
from app.services.waitlist_service import SeatHandover, after_seats_taken, line_goes_first


class WithdrawalService:
    """Every way a place is given back.

    A player leaving, the host taking a player out or calling the whole game off, a
    brought-along friend's time to say yes running out, and an account being deleted.
    """

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        offers: SeatOfferRepository,
        notifications: NotificationRepository,
        attendance: AttendanceRepository,
        transfers: HostTransferRepository,
        users: UserRepository,
        guard: CapacityGuard,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._offers = offers
        self._notifications = notifications
        self._attendance = attendance
        self._transfers = transfers
        self._users = users
        self._guard = guard
        self._handover = SeatHandover(games, participations, offers, notifications, guard)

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
        ensure_not_closed(game)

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

    async def reduce_guests(self, game_id: int, user: User, guests: int) -> None:
        """Change how many guests the player brings.

        Fewer: the seats they held go to the waitlist at once. Nothing is recorded
        against the player; leaving the game altogether is `cancel`.

        More: a seated player asks the host (`_request_more_guests`), whatever the
        game's `guests_need_approval` says; the seats are taken only when the host says
        yes (`approve_guests`). Asking for the number they bring now withdraws the
        request. The host is the exception: it is their game, and their guests take
        free seats at once (`_add_host_guests`).

        A request that waited for the host only because of its guests (a FREE game
        whose host approves those) no longer needs the answer once the guests are
        gone: the player is seated at once, or waitlisted when no seat is free. A
        waiting player who now needs fewer seats is seated if they fit.
        """
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        await self._games.lock_seats(game_id, exclusive=True)
        row = (await self._participations.lock_for_users(game_id, [user.id])).get(user.id)
        if row is None or not row.is_active:
            raise NotParticipatingError(game_id)
        ensure_not_closed(game)
        if game.host_id == user.id and guests > row.guest_count:
            await self._add_host_guests(game, row, guests)
            return
        if guests > row.guest_count:
            await self._request_more_guests(game, row, user, guests)
            return
        if guests == row.guest_count:
            if row.requested_guest_count is None:
                raise GuestsNotReducedError(game_id)
            row.requested_guest_count = None  # withdraws the request
            await self._session.commit()
            return
        if guests < 0:
            raise GuestsNotReducedError(game_id)
        row.requested_guest_count = None
        freed = 0
        if row.status == ParticipationStatus.JOINED or (
            row.status == ParticipationStatus.WAITLISTED
            and await self._offers.lock_open(row.id) is not None
        ):
            # Seated, or a seat is being held for them: those seats are counted taken.
            freed = row.guest_count - guests
        was_waiting = row.status == ParticipationStatus.WAITLISTED and not freed
        row.guest_count = guests
        if row.status == ParticipationStatus.PENDING and not game.needs_approval(guests):
            await self._apply_without_approval(game_id, row)
        await self._session.flush()
        if freed or was_waiting:
            # Also with nothing freed: the smaller group may fit the seats that are free.
            await self._handover.pass_on(game_id, freed)
        await self._session.commit()

    async def _request_more_guests(
        self, game: Game, row: Participation, user: User, guests: int
    ) -> None:
        """A seated player asks the host to bring more guests. Nothing is taken yet.

        Only a seated player: one who waits for a seat or for the host's answer
        cancels and applies again, so the extra guests never jump the line. A new
        request replaces the one before it.
        """
        if row.status != ParticipationStatus.JOINED or row.awaiting_confirmation:
            raise GuestsNotSeatedError(game.id)
        if guests > game.guest_limit:
            raise GroupTooLargeError(game.max_group_size)
        row.requested_guest_count = guests
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=game.host_id,
                    kind=NotificationKind.GUESTS_REQUESTED,
                    game_id=game.id,
                    dedupe_key=f"guests-requested:{row.id}:{uuid4().hex}",
                    data={
                        "user_id": user.id,
                        "nickname": user.nickname,
                        "participation_id": row.id,
                        "guests": guests,
                        "current": row.guest_count,
                    },
                )
            ]
        )
        await self._session.commit()

    async def approve_guests(self, game_id: int, participation_id: int, host: User) -> None:
        """Host only: let a seated player bring the guests they asked for.

        The extra guests take free seats at once, or the answer fails with 409 and the
        request stays open. Refused as well when the game takes fewer guests by now.
        """
        game, row = await self._guest_request(game_id, participation_id, host)
        guests = row.requested_guest_count
        assert guests is not None
        if guests > game.guest_limit:
            raise GroupTooLargeError(game.max_group_size)
        # Like any request the host approves, it does not wait in the automatic line.
        if not await self._guard.try_reserve(game_id, guests - row.guest_count):
            raise GameFullError(game_id)
        row.guest_count = guests
        row.requested_guest_count = None
        await self._notify_guests_answer(NotificationKind.GUESTS_APPROVED, game_id, row, guests)
        await self._session.flush()
        await after_seats_taken(self._games, self._participations, self._notifications, game_id, [])
        await self._session.commit()

    async def reject_guests(self, game_id: int, participation_id: int, host: User) -> None:
        """Host only: say no to more guests. The player keeps the guests they had."""
        _, row = await self._guest_request(game_id, participation_id, host)
        guests = row.requested_guest_count
        assert guests is not None
        row.requested_guest_count = None
        await self._notify_guests_answer(NotificationKind.GUESTS_REJECTED, game_id, row, guests)
        await self._session.commit()

    async def _guest_request(
        self, game_id: int, participation_id: int, host: User
    ) -> tuple[Game, Participation]:
        """The open request for more guests, locked like every change to seats."""
        game = await open_game(self._games, game_id)
        await self._games.lock_seats(game_id, exclusive=True)
        row = await self._participations.lock(participation_id)
        if (
            row is None
            or row.game_id != game_id
            or row.status != ParticipationStatus.JOINED
            or row.requested_guest_count is None
        ):
            raise RequestNotFoundError(participation_id)
        # Read under the lock: the game may have just been handed to someone else.
        if (await self._games.seat_state(game_id)).host_id != host.id:
            raise NotHostError(game_id)
        return game, row

    async def _notify_guests_answer(
        self, kind: NotificationKind, game_id: int, row: Participation, guests: int
    ) -> None:
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=row.user_id,
                    kind=kind,
                    game_id=game_id,
                    dedupe_key=f"{kind.value.lower()}:{row.id}:{uuid4().hex}",
                    data={"guests": guests},
                )
            ]
        )

    async def _add_host_guests(self, game: Game, row: Participation, guests: int) -> None:
        """The host brings more guests: they take free seats at once, ahead of the line.

        The caller holds the game's exclusive seat lock. Refused when not enough seats
        are free: players already seated keep their places.
        """
        if guests > host_guest_limit(game.capacity):
            raise GroupTooLargeError(host_guest_limit(game.capacity) + 1)
        if not await self._guard.try_reserve(game.id, guests - row.guest_count):
            raise GameFullError(game.id)
        row.guest_count = guests
        await self._session.flush()
        await after_seats_taken(self._games, self._participations, self._notifications, game.id, [])
        await self._session.commit()

    async def _apply_without_approval(self, game_id: int, row: Participation) -> None:
        """Seat a request that no longer waits for the host, or put it on the waitlist."""
        if not await line_goes_first(
            self._games, self._participations, game_id
        ) and await self._guard.try_reserve(game_id, row.seats):
            row.status = ParticipationStatus.JOINED
            row.attendance = None  # seated again: a late cancellation from before is lifted
            await self._session.flush()
            await after_seats_taken(
                self._games, self._participations, self._notifications, game_id, [row.user_id]
            )
        else:
            row.status = ParticipationStatus.WAITLISTED
            row.waitlist_no = await self._participations.next_waitlist_no()

    async def remove(self, game_id: int, participation_id: int, host: User) -> None:
        """Host only: take a seated or waiting player out of the game.

        They cannot apply to this game again. Their seat goes to the waitlist like any
        other freed seat, and nothing is recorded against their attendance. Pending
        requests are answered with `reject` instead.
        """
        game = await open_game(self._games, game_id)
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

    async def _vacate(self, game_id: int, row: Participation) -> int:
        """Take the row out of the game. Returns the seats this frees: 0, or the
        player's own and their guests'.

        The caller holds the game's exclusive seat lock and the row's lock, and passes
        freed seats on with `SeatHandover` before committing.
        """
        freed = 0
        if row.status == ParticipationStatus.JOINED:
            freed = row.seats
            # A game cannot be handed to someone who is no longer in it.
            await self._transfers.cancel_pending_to(game_id, row.user_id, datetime.now(UTC))
        elif row.status == ParticipationStatus.WAITLISTED:
            offer = await self._offers.lock_open(row.id)
            if offer is not None:
                # Turning down a held seat: it moves on to the next in line.
                offer.status = SeatOfferStatus.DECLINED
                freed = row.seats
        row.status = _CANCELLED
        row.waitlist_no = None
        row.confirm_by = None
        row.requested_guest_count = None
        return freed

    async def _notify_companion_left(
        self, game_id: int, row: Participation, inviter_id: int, reason: str
    ) -> None:
        """Tell whoever brought the player along that they will not be coming."""
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=inviter_id,
                    kind=NotificationKind.COMPANION_DECLINED,
                    game_id=game_id,
                    dedupe_key=f"companion-declined:{row.id}:{int(row.joined_at.timestamp())}",
                    data={
                        "user_id": row.user_id,
                        "nickname": await self._users.nickname_of(row.user_id),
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


_CANCELLED = ParticipationStatus.CANCELLED
