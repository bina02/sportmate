from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.abuse import confirm_deadline
from app.domain.enums import ConversationType, NotificationKind, ParticipationStatus
from app.domain.notifications import Notification
from app.domain.schedule import MIN_PLAYERS_CHECK_BEFORE
from app.domain.time import start_of_day
from app.models import Conversation, Game, Participation, User
from app.repositories.block_repository import BlockRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameFilters, GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.sport_repository import SportRepository
from app.repositories.venue_repository import VenueRepository
from app.schemas.game import GameCreate


class GameNotFoundError(Exception):
    pass


class InvalidGameError(Exception):
    """The request is well-formed but refers to something that does not exist."""


class ScheduleConflictError(Exception):
    """These users already have a live game (joined, waiting or pending) at that time."""

    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class NotFriendsError(Exception):
    """Only friends can be added as members when posting a game."""

    def __init__(self, user_ids: list[int]) -> None:
        super().__init__(user_ids)
        self.user_ids = user_ids


class GameService:
    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        sports: SportRepository,
        venues: VenueRepository,
        schedules: ScheduleRepository,
        blocks: BlockRepository,
        friendships: FriendshipRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._sports = sports
        self._venues = venues
        self._schedules = schedules
        self._blocks = blocks
        self._friendships = friendships
        self._notifications = notifications

    async def create(self, host: User, data: GameCreate) -> Game:
        """Post a game. The host takes the first seat, and friends already coming with
        them (`member_ids`) take theirs at once, without going through an application.
        Each friend still has to say yes, as when brought along to someone else's game.
        """
        sport = (await self._sports.get_by_codes({data.sport})).get(data.sport)
        if sport is None:
            raise InvalidGameError(f"Unknown sport code: {data.sport}")

        game = Game(
            host_id=host.id,
            sport_id=sport.id,
            sport_name=data.sport_name,
            title=data.title,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            capacity=data.capacity,
            # The sport's usual minimum, but never more than the roster itself.
            min_players=data.min_players or min(sport.min_players, data.capacity),
            join_policy=data.join_policy,
            allow_companions=data.allow_companions,
            skill_level=data.skill_level,
            booking_status=data.booking_status,
            court_no=data.court_no or None,
            fee_note=data.fee_note or None,
            notes=data.notes or None,
            # The host plays in their own game and holds the first seat.
            current_count=1 + len(data.member_ids),
        )
        if data.venue_id is not None:
            venue = await self._venues.get(data.venue_id)
            if venue is None:
                raise InvalidGameError(f"Venue {data.venue_id} not found")
            game.venue_id = venue.id
            game.area = venue.area
        else:
            assert data.location is not None  # GameCreate requires one of the two
            game.location_lat = data.location.lat
            game.location_lng = data.location.lng
            game.location_note = data.location.note
            game.area = data.location.area

        members = list(data.member_ids)
        if members:
            friends = await self._friendships.friend_ids_among(host.id, members)
            not_friends = [uid for uid in members if uid not in friends]
            if not_friends:
                raise NotFriendsError(not_friends)

        # The host plays too, so they cannot host two games at the same time or host
        # one while signed up for another. The same goes for the friends they bring.
        everyone = [host.id, *members]
        await self._schedules.lock(everyone)
        busy = await self._schedules.busy_user_ids(everyone, data.starts_at, data.ends_at)
        if busy:
            raise ScheduleConflictError([uid for uid in everyone if uid in busy])
        # Posted less than 24 hours ahead: the host knows how many are coming, so the
        # minimum-players check does not apply.
        now = datetime.now(UTC)
        if data.starts_at - now < MIN_PLAYERS_CHECK_BEFORE:
            game.min_players_checked_at = now

        self._games.add(game)
        await self._session.flush()
        self._session.add(
            Participation(game_id=game.id, user_id=host.id, status=ParticipationStatus.JOINED)
        )
        # Friends the host lists hold their seat until they say yes, like companions.
        deadline = confirm_deadline(now, data.starts_at)
        for uid in members:
            self._session.add(
                Participation(
                    game_id=game.id,
                    user_id=uid,
                    status=ParticipationStatus.JOINED,
                    invited_by_id=host.id,
                    confirm_by=deadline,
                )
            )
        await self._notifications.enqueue(
            Notification(
                user_id=uid,
                kind=NotificationKind.ADDED_BY_FRIEND,
                game_id=game.id,
                dedupe_key=f"added-by-host:{game.id}:{uid}",
                data={
                    "user_id": host.id,
                    "nickname": host.nickname,
                    "by_host": True,
                    "status": "JOINED",
                    "confirm_by": deadline.isoformat(),
                },
            )
            for uid in members
        )
        # Every game comes with its chat.
        self._session.add(Conversation(type=ConversationType.GAME, game_id=game.id))
        await self._session.commit()
        return await self.get(game.id)

    async def get(self, game_id: int) -> Game:
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        return game

    async def blocked_user_joined(self, game_id: int, viewer: User | None) -> bool:
        """Whether someone the viewer has blocked holds a seat in the game.

        The app shows a warning and asks once more before the viewer applies.
        """
        return viewer is not None and await self._blocks.blocked_user_in_game(viewer.id, game_id)

    async def search(
        self,
        *,
        viewer: User | None,
        only_with_friends: bool,
        sport: str | None,
        area: str | None,
        date_from: date | None,
        date_to: date | None,
        only_with_seats: bool,
        limit: int,
        offset: int,
    ) -> Sequence[Game]:
        """Upcoming games that are still on, soonest first. Dates are Okinawa dates."""
        now = datetime.now(UTC)
        starts_from = max(now, start_of_day(date_from)) if date_from else now
        starts_before = start_of_day(date_to) + timedelta(days=1) if date_to else None
        filters = GameFilters(
            starts_from=starts_from,
            starts_before=starts_before,
            sport=sport,
            area=area,
            only_with_seats=only_with_seats,
            viewer_id=viewer.id if viewer else None,
            only_with_friends=only_with_friends,
        )
        return await self._games.search(filters, limit=limit, offset=offset)
