"""The read side of participation: who is in a game, and a player's own games.

Nothing here takes a lock or changes a row. Taking and giving back places is
`ParticipationService` and `WithdrawalService`.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.domain.enums import JoinPolicy, ParticipationStatus
from app.domain.errors import GameNotFoundError
from app.domain.waitlist import keeps_seats_for_first_in_line
from app.models import Game, Participation, User
from app.repositories.game_repository import GameRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.seat_offer_repository import SeatOfferRepository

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
    # The free seats are being kept for the first group in line: a new application
    # joins the waitlist even though the game is not full.
    line_goes_first: bool = False


@dataclass(frozen=True)
class MyGame:
    game: Game
    participation: Participation
    waitlist_position: int | None
    offer_expires_at: datetime | None
    # Requests waiting for the host's answer; 0 in games the player does not host.
    pending_count: int = 0


class ParticipationQueryService:
    """Rosters and the "my games" list, with places in line and held seats."""

    def __init__(
        self,
        games: GameRepository,
        participations: ParticipationRepository,
        offers: SeatOfferRepository,
    ) -> None:
        self._games = games
        self._participations = participations
        self._offers = offers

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
        waitlist_count = counts.get(ParticipationStatus.WAITLISTED, 0)
        return RosterView(
            game=game,
            joined=joined,
            pending_count=counts.get(ParticipationStatus.PENDING, 0),
            waitlist_count=waitlist_count,
            line_goes_first=(
                waitlist_count > 0
                and game.join_policy == JoinPolicy.FREE
                and keeps_seats_for_first_in_line(
                    datetime.now(UTC), game.starts_at, game.current_count, game.min_players
                )
            ),
            pending=pending,
            waitlist=waitlist,
            me=me,
            my_group=my_group,
            offers=await self._offers.open_for_game(game_id),
            waitlist_positions=await waitlist_positions(
                self._participations, [*(waitlist or []), *([me] if me else []), *my_group]
            ),
        )

    async def overlapping(self, user: User, starts_at: datetime, ends_at: datetime) -> list[Game]:
        """The player's live games that overlap a slot, soonest first."""
        return list(await self._participations.live_games_overlapping(user.id, starts_at, ends_at))

    async def games_of(
        self, user: User, *, upcoming: bool, limit: int, offset: int
    ) -> list["MyGame"]:
        """The player's own games for the "my games" list, with their status in each."""
        rows = await self._participations.of_user(
            user.id, now=datetime.now(UTC), upcoming=upcoming, limit=limit, offset=offset
        )
        offers = await self._offers.open_for([row.id for row, _ in rows])
        positions = await waitlist_positions(self._participations, [row for row, _ in rows])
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


async def waitlist_positions(
    participations: ParticipationRepository, rows: Sequence[Participation]
) -> dict[int, int]:
    """Place in line of each waiting row (participation id -> place), in one query."""
    waiting = [
        row
        for row in rows
        if row.status == ParticipationStatus.WAITLISTED and row.waitlist_no is not None
    ]
    places = await participations.waitlist_positions(
        {(row.game_id, row.waitlist_no) for row in waiting}
    )
    # A row seated since it was read has no place any more.
    return {
        row.id: places[key] for row in waiting if (key := (row.game_id, row.waitlist_no)) in places
    }
