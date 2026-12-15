"""Fixed-window counters in Redis, for limits on how often a user may do something."""

from dataclasses import dataclass

from redis.asyncio import Redis

# KEYS[1] = counter, ARGV[1] = window in seconds. Counts the call and returns the new
# count with the seconds left in the window. The window starts with the first call.
_HIT_LUA = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    retry_after: int


class RateLimiter:
    """`limit` calls per `window` seconds for each key.

    The count and its expiry are set in one Lua script, so concurrent calls never see
    a counter without an expiry, and a crash cannot leave a key that never resets.
    """

    def __init__(self, redis: Redis, prefix: str = "ratelimit") -> None:
        self._redis = redis
        self._prefix = prefix

    async def hit(self, key: str, *, limit: int, window: int) -> Verdict:
        """Count one call and say whether it is within the limit. `limit` 0: no limit."""
        if limit <= 0:
            return Verdict(True, 0)
        count, ttl = await self._redis.eval(_HIT_LUA, 1, f"{self._prefix}:{key}", window)
        return Verdict(int(count) <= limit, max(int(ttl), 1))

    async def peek(self, key: str, *, limit: int) -> Verdict:
        """Whether one more call would be within the limit, without counting it."""
        if limit <= 0:
            return Verdict(True, 0)
        full_key = f"{self._prefix}:{key}"
        count = await self._redis.get(full_key)
        if count is None or int(count) < limit:
            return Verdict(True, 0)
        return Verdict(False, max(await self._redis.ttl(full_key), 1))

    async def add(self, key: str, *, window: int) -> None:
        """Count a call that `peek` let through."""
        await self._redis.eval(_HIT_LUA, 1, f"{self._prefix}:{key}", window)
