from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import ParticipationStatus
from app.domain.errors import GameNotFoundError, ScheduleConflictError
from app.domain.schedule import MIN_PLAYERS_CHECK_BEFORE
from app.domain.time import start_of_day
from app.models import Game, Participation, User
from app.repositories.block_repository import BlockRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.game_repository import GameFilters, GameRepository, GeoPoint
from app.repositories.municipality_repository import MunicipalityRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.sport_repository import SportRepository
from app.repositories.venue_repository import VenueRepository
from app.schemas.game import GameCreate

NO_MUNICIPALITY = "No Okinawa municipality at this location"


class InvalidGameError(Exception):
    """The request is well-formed but refers to something that does not exist."""


class GameService:
    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        conversations: ConversationRepository,
        sports: SportRepository,
        venues: VenueRepository,
        schedules: ScheduleRepository,
        blocks: BlockRepository,
        municipalities: MunicipalityRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._conversations = conversations
        self._sports = sports
        self._venues = venues
        self._schedules = schedules
        self._blocks = blocks
        self._municipalities = municipalities

    async def create(self, host: User, data: GameCreate) -> Game:
        """Post a game. The host takes the first seat; everyone else applies for one."""
        sport = (await self._sports.get_by_codes({data.sport})).get(data.sport)
        if sport is None:
            raise InvalidGameError(f"Unknown sport code: {data.sport}")

        game = Game(
            host_id=host.id,
            sport_id=sport.id,
            sport_name=data.sport_name,
            title=data.title,
            tagline=data.tagline or None,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            capacity=data.capacity,
            # The sport's usual minimum, but never more than the roster itself.
            min_players=data.min_players or min(sport.min_players, data.capacity),
            join_policy=data.join_policy,
            # Every application is for one seat: applying together with friends is gone.
            allow_companions=False,
            # Friends without an account, held on the player's own seat ("+3").
            max_guests=data.max_guests,
            guests_need_approval=data.guests_need_approval,
            skill_level=data.skill_level,
            booking_status=data.booking_status,
            court_no=data.court_no or None,
            fee_note=data.fee_note or None,
            notes=data.notes or None,
            # The host plays in their own game and holds the first seat.
            current_count=1 + data.host_guests,
        )
        if data.venue_id is not None:
            venue = await self._venues.get(data.venue_id)
            if venue is None:
                raise InvalidGameError(f"Venue {data.venue_id} not found")
            game.place_at_venue(venue)
        else:
            assert data.location is not None  # GameCreate requires one of the two
            loc = data.location
            # The pin decides the area; the host never names it.
            area = await self._municipalities.at(loc.lat, loc.lng)
            if area is None:
                raise InvalidGameError(NO_MUNICIPALITY)
            game.pin(loc.lat, loc.lng, loc.note, area)

        # The host plays too, so they cannot host two games at the same time or host
        # one while signed up for another.
        await self._schedules.lock([host.id])
        if await self._schedules.busy_user_ids([host.id], data.starts_at, data.ends_at):
            raise ScheduleConflictError([host.id])
        # Posted less than 24 hours ahead: the host knows how many are coming, so the
        # minimum-players check does not apply.
        now = datetime.now(UTC)
        if data.starts_at - now < MIN_PLAYERS_CHECK_BEFORE:
            game.min_players_checked_at = now

        self._games.add(game)
        await self._session.flush()
        self._participations.add(
            Participation(
                game_id=game.id,
                user_id=host.id,
                status=ParticipationStatus.JOINED,
                guest_count=data.host_guests,
            )
        )
        if data.host_guests and game.current_count >= game.capacity:
            # The host filled it with their own guests: nothing is left to wait for.
            await self._session.flush()
            await self._games.confirm_if_full(game.id)
        # Every game comes with its chat.
        self._conversations.add_for_game(game.id)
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
        within_hours: int | None = None,
        sports: tuple[str, ...] = (),
        near: GeoPoint | None = None,
        radius_km: float | None = None,
        nearest_first: bool = False,
        exclude_own: bool = False,
    ) -> list[tuple[Game, float | None, int | None]]:
        """Upcoming games that are still on, soonest (or nearest) first.

        Games under way whose host is calling for substitutes (急募) come first, when
        the dates asked for include today; each comes with the seats the call still
        has (None for the other games). Dates are Okinawa dates. `within_hours` keeps
        games starting in the next few hours. With `near`, each game comes with its
        distance in metres.
        """
        now = datetime.now(UTC)
        starts_from = max(now, start_of_day(date_from)) if date_from else now
        starts_before = start_of_day(date_to) + timedelta(days=1) if date_to else None
        if within_hours is not None:
            soon = now + timedelta(hours=within_hours)
            starts_before = min(starts_before, soon) if starts_before else soon
        filters = GameFilters(
            starts_from=starts_from,
            starts_before=starts_before,
            sport=sport,
            sports=sports,
            area=area,
            only_with_seats=only_with_seats,
            viewer_id=viewer.id if viewer else None,
            only_with_friends=only_with_friends,
            near=near,
            within_m=radius_km * 1000 if radius_km is not None else None,
            order_by_distance=nearest_first,
            exclude_viewers_own=exclude_own,
            urgent_at=now if starts_from == now else None,
        )
        return await self._games.search(filters, limit=limit, offset=offset)
