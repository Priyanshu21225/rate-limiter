"""Unit tests for SlidingWindowRateLimiter (mocked Redis script)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.rate_limit import RateLimitResult, SlidingWindowRateLimiter


@pytest.mark.asyncio
async def test_check_allowed_parses_lua_result():
    redis = MagicMock()
    script = AsyncMock(return_value=[1, 4])
    redis.register_script.return_value = script
    lim = SlidingWindowRateLimiter(redis, "p:")
    r = await lim.check(
        identifier="user",
        bucket="api",
        max_requests=10,
        window_seconds=60.0,
    )
    assert r == RateLimitResult(allowed=True, remaining=4, retry_after_sec=0)
    script.assert_awaited_once()
    assert script.await_args.kwargs["keys"][0] == "p:user:api"


@pytest.mark.asyncio
async def test_check_denied_parses_retry_after():
    redis = MagicMock()
    script = AsyncMock(return_value=[0, 3])
    redis.register_script.return_value = script
    lim = SlidingWindowRateLimiter(redis, "p:")
    r = await lim.check(
        identifier="x",
        bucket="y",
        max_requests=1,
        window_seconds=10.0,
    )
    assert r == RateLimitResult(allowed=False, remaining=0, retry_after_sec=3)
