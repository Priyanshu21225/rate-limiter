"""Sliding-window rate limiting using Redis ZSET + Lua (atomic trim, count, optional add)."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redis.asyncio import Redis

# KEYS[1] = redis key
# ARGV: now, window_sec, max_requests, member, ttl_sec
_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
local ttl = tonumber(ARGV[5])

redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = redis.call('ZCARD', key)
if count < limit then
  redis.call('ZADD', key, now, member)
  redis.call('EXPIRE', key, ttl)
  local remaining = limit - count - 1
  return {1, remaining}
end

local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local oldest_score = tonumber(oldest[2])
local retry_after = math.ceil(oldest_score + window - now)
if retry_after < 0 then
  retry_after = 0
end
return {0, retry_after}
"""


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_sec: int


class SlidingWindowRateLimiter:
    def __init__(self, redis: Redis, key_prefix: str = "rl:") -> None:
        self._redis = redis
        self._key_prefix = key_prefix
        self._script = self._redis.register_script(_SLIDING_WINDOW_LUA)

    def _bucket_key(self, identifier: str, bucket: str) -> str:
        safe_id = identifier.replace(":", "_")
        safe_bucket = bucket.replace(":", "_")
        return f"{self._key_prefix}{safe_id}:{safe_bucket}"

    async def check(
        self,
        *,
        identifier: str,
        bucket: str,
        max_requests: int,
        window_seconds: float,
    ) -> RateLimitResult:
        now = time.time()
        key = self._bucket_key(identifier, bucket)
        member = f"{now}:{uuid.uuid4().hex}"
        ttl = int(window_seconds) + 2

        raw = await self._script(
            keys=[key],
            args=[now, window_seconds, max_requests, member, ttl],
        )
        allowed = int(raw[0]) == 1
        second = int(raw[1])
        if allowed:
            return RateLimitResult(
                allowed=True,
                remaining=second,
                retry_after_sec=0,
            )
        return RateLimitResult(
            allowed=False,
            remaining=0,
            retry_after_sec=second,
        )
