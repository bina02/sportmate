"""`CapacityGuard` implementations and the factory that picks one from settings.

Four ways to answer "are there `n` seats left, and if so take them":

| Setting              | How                                                         |
| -------------------- | ----------------------------------------------------------- |
| `naive`              | Read the count, compare, write it back. Overbooks; kept as  |
|                      | the baseline that the tests and load runs reproduce.        |
| `pessimistic_lock`   | Lock the game row, then read, compare and write.            |
| `conditional_update` | One `UPDATE ... WHERE current_count + n <= capacity`.        |
| `redis_counter`      | A Lua script on a Redis counter admits or turns away the    |
|                      | request; admitted ones are then written to PostgreSQL.      |

See docs/concurrency.md for how they compare under load.
"""

from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.capacity import CapacityGuard
from app.models import Game
from app.models.game import LIVE_GAME_STATUSES


def _take(game_id: int, seats: int):
    """The conditional UPDATE shared by every strategy that must not overbook."""
    return (
        update(Game)
        .where(
            Game.id == game_id,
            Game.current_count + seats <= Game.capacity,
            Game.status.in_(LIVE_GAME_STATUSES),
        )
        .values(current_count=Game.current_count + seats, version=Game.version + 1)
        .execution_options(synchronize_session=False)
    )


def _give_back(game_id: int, seats: int):
    return (
        update(Game)
        .where(Game.id == game_id, Game.current_count >= seats)
        .values(current_count=Game.current_count - seats, version=Game.version + 1)
        .execution_options(synchronize_session=False)
    )


class NaiveGuard:
    """Read, compare in Python, write the new total. Not safe; do not deploy.

    Two requests that read the same count both decide there is room and both write
    `count + n`: one write is lost, the counter still looks valid, and the game ends up
    with more joined players than seats. The CHECK constraint cannot catch it because
    the counter itself never exceeds the capacity.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _read(self, game_id: int):
        stmt = select(Game.current_count, Game.capacity, Game.status).where(Game.id == game_id)
        return (await self._session.execute(stmt)).one_or_none()

    async def _write(self, game_id: int, count: int) -> None:
        await self._session.execute(
            update(Game)
            .where(Game.id == game_id)
            .values(current_count=count, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )

    async def try_reserve(self, game_id: int, seats: int) -> bool:
        row = await self._read(game_id)
        if row is None or row.status not in LIVE_GAME_STATUSES:
            return False
        if row.current_count + seats > row.capacity:
            return False
        await self._write(game_id, row.current_count + seats)
        return True

    async def release(self, game_id: int, seats: int) -> None:
        row = await self._read(game_id)
        if row is not None and row.current_count >= seats:
            await self._write(game_id, row.current_count - seats)

    async def capacity_changed(self, game_id: int) -> None:
        """Nothing is cached: the next reservation reads the new capacity."""


class PessimisticLockGuard:
    """`SELECT ... FOR NO KEY UPDATE` on the game row, then read, compare and write.

    Every request for the same game queues on the row lock and holds it until its
    transaction ends, so the check always sees the committed count.

    The lock is `FOR NO KEY UPDATE`, not `FOR UPDATE`. A request has already inserted
    its participation rows when it gets here, and that insert's foreign-key check holds
    `FOR KEY SHARE` on the game row. `FOR UPDATE` conflicts with that lock, so two
    requests would each wait for the other's key-share lock and deadlock. `FOR NO KEY
    UPDATE` is what a plain UPDATE of non-key columns takes, and is all that is needed.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_reserve(self, game_id: int, seats: int) -> bool:
        stmt = (
            select(Game.current_count, Game.capacity, Game.status)
            .where(Game.id == game_id)
            .with_for_update(key_share=True)
        )
        row = (await self._session.execute(stmt)).one_or_none()
        if row is None or row.status not in LIVE_GAME_STATUSES:
            return False
        if row.current_count + seats > row.capacity:
            return False
        await self._session.execute(
            update(Game)
            .where(Game.id == game_id)
            .values(current_count=Game.current_count + seats, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )
        return True

    async def release(self, game_id: int, seats: int) -> None:
        await self._session.execute(_give_back(game_id, seats))

    async def capacity_changed(self, game_id: int) -> None:
        """Nothing is cached: the next reservation reads the new capacity."""


class ConditionalUpdateGuard:
    """One `UPDATE ... WHERE current_count + n <= capacity AND status IN (OPEN, CONFIRMED)`.

    PostgreSQL re-checks the WHERE clause against the latest row version when two
    transactions update the same game, so concurrent requests cannot both take the
    last seat, and no explicit lock is held between reading and writing.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_reserve(self, game_id: int, seats: int) -> bool:
        result = await self._session.execute(_take(game_id, seats))
        return result.rowcount == 1

    async def release(self, game_id: int, seats: int) -> None:
        await self._session.execute(_give_back(game_id, seats))

    async def capacity_changed(self, game_id: int) -> None:
        """Nothing is cached: the next reservation reads the new capacity."""


# KEYS[1] = seats-left counter, ARGV[1] = seats wanted.
# -1: no counter yet (the caller loads it and retries), 0: not enough left, 1: taken.
_RESERVE_LUA = """
local left = redis.call('GET', KEYS[1])
if not left then return -1 end
if tonumber(left) < tonumber(ARGV[1]) then return 0 end
redis.call('DECRBY', KEYS[1], ARGV[1])
return 1
"""

# Only an existing counter is adjusted; a missing one is reloaded from PostgreSQL.
_RELEASE_LUA = """
if redis.call('EXISTS', KEYS[1]) == 1 then redis.call('INCRBY', KEYS[1], ARGV[1]) end
return 1
"""


class RedisCounterGuard:
    """Seats left are counted in Redis; PostgreSQL stays the record.

    A Lua script checks and decrements `game:{id}:seats_left` in one step. Redis runs
    scripts one at a time, so of any number of concurrent requests only as many get
    through as there are seats, and the rest are turned away without touching the game
    row. A request that gets through then writes the seat to PostgreSQL with the same
    conditional UPDATE as `ConditionalUpdateGuard`.

    Redis and PostgreSQL cannot commit together, so the counter may drift:

    - A transaction that rolls back, or a process that dies, after the Redis decrement
      leaves the counter too low. Nobody is overbooked; the seat shows as taken until
      the counter expires (`COUNTER_TTL_SECONDS`) and is reloaded from PostgreSQL.
    - A counter that is too high (a reload that ran while other requests were still
      in flight, a cancellation that rolled back) lets a request through that the
      conditional UPDATE then refuses. The counter is dropped and reloaded.

    Either way the database decides, and `current_count <= capacity` holds.
    """

    COUNTER_TTL_SECONDS = 60

    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self._session = session
        self._redis = redis

    @staticmethod
    def key(game_id: int) -> str:
        return f"game:{game_id}:seats_left"

    async def try_reserve(self, game_id: int, seats: int) -> bool:
        key = self.key(game_id)
        outcome = await self._redis.eval(_RESERVE_LUA, 1, key, seats)
        if outcome == -1:
            await self._load(game_id)
            outcome = await self._redis.eval(_RESERVE_LUA, 1, key, seats)
        if outcome != 1:
            return False
        result = await self._session.execute(_take(game_id, seats))
        if result.rowcount != 1:
            # The counter said yes and the database said no: the counter is wrong.
            await self._redis.delete(key)
            return False
        return True

    async def release(self, game_id: int, seats: int) -> None:
        await self._session.execute(_give_back(game_id, seats))
        await self._redis.eval(_RELEASE_LUA, 1, self.key(game_id), seats)

    async def capacity_changed(self, game_id: int) -> None:
        """Drop the counter so the next reservation reloads it from the new capacity."""
        await self._redis.delete(self.key(game_id))

    async def _load(self, game_id: int) -> None:
        """Create the counter from the committed row unless another request just did."""
        stmt = select(Game.capacity - Game.current_count).where(
            Game.id == game_id, Game.status.in_(LIVE_GAME_STATUSES)
        )
        left = await self._session.scalar(stmt)
        await self._redis.set(self.key(game_id), left or 0, nx=True, ex=self.COUNTER_TTL_SECONDS)


def build_capacity_guard(strategy: str, session: AsyncSession, redis: Redis) -> CapacityGuard:
    match strategy:
        case "naive":
            return NaiveGuard(session)
        case "pessimistic_lock":
            return PessimisticLockGuard(session)
        case "conditional_update":
            return ConditionalUpdateGuard(session)
        case "redis_counter":
            return RedisCounterGuard(session, redis)
    raise ValueError(f"Unknown capacity guard: {strategy}")
