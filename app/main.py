"""FastAPI app with Redis sliding-window rate limiting."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from redis.asyncio import from_url

from app.config import rate_limit_key_prefix, redis_url
from app.deps import rate_limit
from app.rate_limit import SlidingWindowRateLimiter


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = from_url(
        redis_url(),
        encoding="utf-8",
        decode_responses=True,
    )
    app.state.rate_limiter = SlidingWindowRateLimiter(
        app.state.redis,
        key_prefix=rate_limit_key_prefix(),
    )
    yield
    await app.state.redis.close()


app = FastAPI(title="Rate limiter demo", lifespan=lifespan)


@app.get("/health")
async def health():
    """No rate limit — use for probes."""
    return {"status": "ok"}


@app.get("/")
async def root():
    """Unlimited welcome endpoint."""
    return {"message": "hello"}


@app.get(
    "/limited",
    dependencies=[
        Depends(rate_limit(10, 60.0, bucket="limited")),
    ],
)
async def limited():
    # 10 requests per 60 seconds per client for this route bucket
    return {"ok": True, "route": "limited"}


@app.get(
    "/strict",
    dependencies=[
        Depends(rate_limit(3, 10.0, bucket="strict")),
    ],
)
async def strict():
    # Stricter: 3 requests per 10 seconds per client
    return {"ok": True, "route": "strict"}
