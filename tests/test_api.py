"""API tests: mocked limiter, optional Redis integration."""

from __future__ import annotations

import asyncio

import httpx
import pytest
import redis as sync_redis
from httpx import ASGITransport
from redis.exceptions import RedisError
from starlette.testclient import TestClient

from app.main import app
from app.rate_limit import RateLimitResult

from .conftest import requires_redis


class FakeLimiter:
    """Deterministic sliding-window behavior for header / status assertions."""

    def __init__(self, allows_before_deny: int, retry_after: int = 7) -> None:
        self._left = allows_before_deny
        self._retry_after = retry_after

    async def check(self, **kwargs):
        if self._left > 0:
            self._left -= 1
            return RateLimitResult(allowed=True, remaining=self._left, retry_after_sec=0)
        return RateLimitResult(
            allowed=False,
            remaining=0,
            retry_after_sec=self._retry_after,
        )


class RedisDownLimiter:
    async def check(self, **kwargs):
        raise RedisError("simulated")


def test_health_no_rate_limit_headers():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert "X-RateLimit-Limit" not in r.headers


def test_strict_429_and_headers():
    with TestClient(app) as client:
        client.app.state.rate_limiter = FakeLimiter(3, retry_after=12)
        for i in range(3):
            r = client.get("/strict")
            assert r.status_code == 200, i
            assert r.headers["X-RateLimit-Limit"] == "3"
            assert r.headers["X-RateLimit-Remaining"] == str(2 - i)
        r = client.get("/strict")
        assert r.status_code == 429
        assert r.json()["detail"] == "Rate limit exceeded"
        assert r.headers["X-RateLimit-Remaining"] == "0"
        assert r.headers["Retry-After"] == "12"


def test_redis_error_503():
    with TestClient(app) as client:
        client.app.state.rate_limiter = RedisDownLimiter()
        r = client.get("/strict")
        assert r.status_code == 503
        assert r.json()["detail"] == "Rate limit service unavailable"


@requires_redis
def test_integration_sliding_window():
    rdb = sync_redis.Redis.from_url("redis://127.0.0.1:6379/0")
    rdb.flushdb()
    rdb.close()

    with TestClient(app) as client:
        for _ in range(3):
            assert client.get("/strict").status_code == 200
        assert client.get("/strict").status_code == 429


@requires_redis
@pytest.mark.asyncio
async def test_concurrent_requests_respect_limit():
    rdb = sync_redis.Redis.from_url("redis://127.0.0.1:6379/0")
    rdb.flushdb()
    rdb.close()

    async with httpx.AsyncClient(
        transport=ASGITransport(app=app, lifespan="on"),
        base_url="http://test",
    ) as client:
        results = await asyncio.gather(*[client.get("/strict") for _ in range(30)])

    ok = sum(1 for r in results if r.status_code == 200)
    denied = sum(1 for r in results if r.status_code == 429)
    assert ok == 3
    assert denied == 27
