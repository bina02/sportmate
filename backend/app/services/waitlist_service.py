"""Handing freed seats to the waitlist."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.capacity import CapacityGuard
from app.domain.enums import JoinPolicy, NotificationKind, ParticipationStatus, SeatOfferStatus
from app.domain.notifications import Notification
from app.domain.schedule import BOOKING_DEADLINE_BEFORE
from app.domain.waitlist import offer_deadline
from app.models import Participation
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.seat_offer_repository import SeatOfferRepository


class SeatHandover:
    """Decides who gets a seat that has just become free.

    Callers hold the game's exclusive seat lock (`GameRepository.lock_seats`) and call
    `pass_on` before they commit. The seats they are giving up are still counted in
    `games.current_count` at that point: a seat that goes to someone waiting changes
    hands without ever being free, so a new application cannot slip in between.
    """

    def __init__(
        self,
        games: GameRepository,
        participations: ParticipationRepository,
        offers: SeatOfferRepository,
        notifications: NotificationRepository,
        guard: CapacityGuard,
    ) -> None:
        self._games = games
        self._participations = participations
        self._offers = offers
        self._notifications = notifications
        self._guard = guard

    async def pass_on(self, game_id: int, freed: int, now: datetime | None = None) -> None:
        """Give `freed` seats, plus any that were already free, to the waitlist.

        Groups are taken in line order. A group that does not fit keeps its place and
        the seats go to the next group that does. Seats nobody waiting can use are
        released and become available to new applications.
        """
        now = now or datetime.now(UTC)
        game = await self._games.seat_state(game_id)
        if game is None:
            return
        takes_players = game.status in LIVE_GAME_STATUSES and game.starts_at > now

        if takes_players and game.join_policy == JoinPolicy.FREE:
            freed = await self._seat_waiting(game_id, freed, game, now)
        elif takes_players and freed and await self._participations.lock_waiting(game_id):
            # Approval games have no automatic order: the host picks from the waitlist.
            await self._notifications.enqueue(
                [
                    Notification(
                        user_id=game.host_id,
                        kind=NotificationKind.WAITLIST_SEAT_FREE,
                        game_id=game_id,
                        dedupe_key=f"seat-free:{game_id}:{uuid4().hex}",
                    )
                ]
            )

        if freed:
            await self._guard.release(game_id, freed)
            await self._games.reopen_if_not_full(game_id)

    async def _seat_waiting(self, game_id: int, freed: int, game, now: datetime) -> int:
        """Seat or make offers to the groups that fit. Returns the freed seats left over."""
        idle = game.capacity - game.current_count
        deadline = offer_deadline(now, game.starts_at)
        for group in await self._participations.lock_waiting(game_id):
            if freed + idle == 0:
                break
            # A player's guests take seats too.
            size = sum(row.seats for row in group)
            if size > freed + idle:
                continue
            # Use the seats being handed over first; take the rest from the free ones.
            from_idle = max(0, size - freed)
            if from_idle and not await self._guard.try_reserve(game_id, from_idle):
                continue
            freed -= size - from_idle
            idle -= from_idle
            if deadline is None:
                await self._seat(game_id, group)
            else:
                await self._offer(game_id, group, deadline)
        if idle == 0 and await self._games.confirm_if_full(game_id):
            await self._notifications.enqueue(
                game_confirmed(
                    game_id,
                    await self._participations.user_ids_with_status(
                        game_id, ParticipationStatus.JOINED
                    ),
                )
            )
            await self._notifications.enqueue(await booking_needed(self._games, game_id))
        return freed

    async def _seat(self, game_id: int, group: list[Participation]) -> None:
        events = []
        for row in group:
            events.append(
                Notification(
                    user_id=row.user_id,
                    kind=NotificationKind.SEAT_CONFIRMED,
                    game_id=game_id,
                    # The waitlist number is unique to this stay on the waitlist.
                    dedupe_key=f"seat-confirmed:{row.id}:{row.waitlist_no}",
                )
            )
            row.status = ParticipationStatus.JOINED
            row.waitlist_no = None
            row.attendance = None  # seated again: a late cancellation from before is lifted
        await self._notifications.enqueue(events)
        await warn_blockers(
            self._participations, self._notifications, game_id, [row.user_id for row in group]
        )

    async def _offer(self, game_id: int, group: list[Participation], deadline: datetime) -> None:
        for row in group:
            self._offers.add(row.id, deadline)
        await self._notifications.enqueue(
            Notification(
                user_id=row.user_id,
                kind=NotificationKind.SEAT_OFFERED,
                game_id=game_id,
                dedupe_key=f"seat-offered:{row.id}:{deadline.isoformat()}",
                data={"expires_at": deadline.isoformat()},
            )
            for row in group
        )


def game_confirmed(game_id: int, user_ids: list[int]) -> list[Notification]:
    """One "the game is on" per player and game, however often it fills up again."""
    return [
        Notification(
            user_id=user_id,
            kind=NotificationKind.GAME_CONFIRMED,
            game_id=game_id,
            dedupe_key=f"game-confirmed:{game_id}:{user_id}",
        )
        for user_id in user_ids
    ]


async def booking_needed(games: GameRepository, game_id: int) -> list[Notification]:
    """Ask the host to book the venue, if they were waiting for the game to fill.

    Once per game, however often it fills up again. The deadline is when the worker
    cancels the game if the host has still not marked the venue booked.
    """
    pending = await games.booking_pending(game_id)
    if pending is None:
        return []
    host_id, starts_at = pending
    return [
        Notification(
            user_id=host_id,
            kind=NotificationKind.BOOKING_NEEDED,
            game_id=game_id,
            dedupe_key=f"booking-needed:{game_id}",
            data={"deadline": (starts_at - BOOKING_DEADLINE_BEFORE).isoformat()},
        )
    ]


async def warn_blockers(
    participations: ParticipationRepository,
    notifications: NotificationRepository,
    game_id: int,
    seated_user_ids: Sequence[int],
) -> None:
    """Tell players already in the game that someone they blocked has been seated.

    Blocking does not keep anyone out of a game. The player who blocked is told, once
    per game and person, and decides whether to stay. The blocked player learns nothing.
    """
    pairs = await participations.joined_blockers_of(game_id, seated_user_ids)
    await notifications.enqueue(
        Notification(
            user_id=blocker_id,
            kind=NotificationKind.BLOCKED_USER_JOINED,
            game_id=game_id,
            dedupe_key=f"blocked-user-joined:{game_id}:{blocker_id}:{blocked_id}",
        )
        for blocker_id, blocked_id in pairs
    )


class WaitlistService:
    """Waitlist work that runs on the clock. Run by the worker.

    Each game is handled in its own transaction under its exclusive seat lock, so the
    jobs can run from several workers and alongside requests.
    """

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        offers: SeatOfferRepository,
        notifications: NotificationRepository,
        handover: SeatHandover,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._offers = offers
        self._notifications = notifications
        self._handover = handover

    async def expire_offers(self, now: datetime | None = None) -> int:
        """Close offers whose time is up and pass their seats on. Returns how many.

        A player who let an offer run out leaves the waitlist: they were asked and did
        not answer, and keeping them first in line would hold the seat up again.
        """
        now = now or datetime.now(UTC)
        expired = 0
        for game_id in await self._offers.game_ids_with_due(now):
            await self._games.lock_seats(game_id, exclusive=True)
            due = await self._offers.lock_due(game_id, now)
            for offer, row in due:
                offer.status = SeatOfferStatus.EXPIRED
                row.status = ParticipationStatus.CANCELLED
                row.waitlist_no = None
            await self._notifications.enqueue(
                Notification(
                    user_id=row.user_id,
                    kind=NotificationKind.SEAT_OFFER_EXPIRED,
                    game_id=game_id,
                    dedupe_key=f"seat-offer-expired:{offer.id}",
                )
                for offer, row in due
            )
            await self._session.flush()
            await self._handover.pass_on(game_id, sum(row.seats for _, row in due), now)
            await self._session.commit()
            expired += len(due)
        return expired

    async def fill_free_seats(self, now: datetime | None = None) -> int:
        """Offer free seats to waiting players who fit. Returns the games looked at.

        Seats are handed over the moment they free up, so this normally finds nothing.
        It is the safety net for the cases where a seat became free outside a request,
        for example a Redis seat counter that was too low and has since been reloaded.
        """
        now = now or datetime.now(UTC)
        game_ids = await self._games.with_free_seats_and_waiters(now)
        await self._session.commit()
        for game_id in game_ids:
            await self._games.lock_seats(game_id, exclusive=True)
            await self._handover.pass_on(game_id, 0, now)
            await self._session.commit()
        return len(game_ids)
