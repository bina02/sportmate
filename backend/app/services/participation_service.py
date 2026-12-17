from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.abuse import MAX_COMPANIONS, confirm_deadline
from app.domain.capacity import CapacityGuard
from app.domain.enums import (
    GameStatus,
    JoinPolicy,
    NotificationKind,
    ParticipationStatus,
    SeatOfferStatus,
)
from app.domain.errors import (
    AlreadyAppliedError,
    GameClosedError,
    GameFullError,
    GameNotFoundError,
    GroupTooLargeError,
    InvalidCompanionsError,
    InvitationExpiredError,
    JoinNotAllowedError,
    NoInvitationError,
    NoSeatOfferError,
    NotFriendsError,
    NotHostError,
    NotPendingError,
    RequestNotFoundError,
    ScheduleConflictError,
    SeatOfferExpiredError,
)
from app.domain.notifications import Notification
from app.models import Game, Participation, User
from app.repositories.block_repository import BlockRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.participation_queries import Roster, waitlist_positions
from app.services.waitlist_service import booking_needed, game_confirmed, warn_blockers

__all__ = ["MAX_COMPANIONS", "ParticipationService"]


class ParticipationService:
    """Taking a place: applying, saying yes, taking a held seat, and the host's answer.

    Seats are only ever taken through the `CapacityGuard`, inside the same transaction
    as the participation rows, so a failure anywhere gives the seats back. Giving
    places back is `WithdrawalService`; reading rosters is `ParticipationQueryService`.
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
        self._blocks = blocks
        self._guard = guard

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
        game = await open_game(self._games, game_id)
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
            await open_game(self._games, game_id)
            self._set_status(rows, ParticipationStatus.WAITLISTED, waitlist_no)

        # Read the answer before committing: the request keeps its one database
        # connection from start to finish instead of queueing for a second one.
        await self._session.flush()
        await self._notify_application(game, user, rows, waitlist_no)
        entries = await self._entries(game, [row.id for row in rows])
        await self._session.commit()
        return entries

    async def confirm(self, game_id: int, user: User) -> None:
        """Say yes to a friend who applied with this player. Their place stops being on hold.

        To say no, leave with `cancel`; no late cancellation is recorded for it.
        """
        await open_game(self._games, game_id)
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

    async def accept_offer(self, game_id: int, user: User) -> None:
        """Take the seat being held for the player. It is already counted as theirs."""
        await open_game(self._games, game_id)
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
            await open_game(self._games, game_id)  # cancelled meanwhile -> GameClosedError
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

    async def _entries(self, game: Game, participation_ids: Sequence[int]) -> Roster:
        """Just these participations, with their place in line.

        The answer to an application. It does not load the rest of the roster, which
        on a popular game is hundreds of waiting players per request.
        """
        rows = await self._participations.get_many(participation_ids)
        # In the order of the request: the applicant first, then their companions.
        rows = sorted(rows, key=lambda row: participation_ids.index(row.id))
        return Roster(
            game, rows, waitlist_positions=await waitlist_positions(self._participations, rows)
        )

    async def _pending_request(
        self, game_id: int, participation_id: int, host: User
    ) -> tuple[Game, Sequence[Participation]]:
        game = await open_game(self._games, game_id)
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


async def open_game(games: GameRepository, game_id: int) -> Game:
    """The game, if it still takes players. Raises GameNotFoundError or GameClosedError."""
    game = await games.get(game_id)
    if game is None:
        raise GameNotFoundError(game_id)
    ensure_not_closed(game)
    return game


def ensure_not_closed(game: Game) -> None:
    if game.status not in (GameStatus.OPEN, GameStatus.CONFIRMED):
        raise GameClosedError(game.id)
    if game.starts_at <= datetime.now(UTC):
        raise GameClosedError(game.id)
