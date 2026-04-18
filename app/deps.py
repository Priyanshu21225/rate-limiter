"""FastAPI dependencies: Redis-backed sliding window rate limit."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from redis.exceptions import RedisError

from app.config import use_x_forwarded_for
from app.rate_limit import SlidingWindowRateLimiter


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


def client_identifier(request: Request) -> str:
    """Client id for rate-limit keys: X-Forwarded-For first hop if configured, else socket IP."""
    if use_x_forwarded_for():
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip() or "unknown"
    if request.client:
        return request.client.host
    return "unknown"


def rate_limit(
    max_requests: int,
    window_seconds: float,
    *,
    bucket: str = "default",
):
    """
    Dependency factory: sliding-window limit per (client_identifier, bucket).
    Sets X-RateLimit-* headers; 429 with Retry-After when exceeded.
    """

    async def _enforce(
        request: Request,
        response: Response,
        limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
    ) -> None:
        ident = client_identifier(request)
        try:
            result = await limiter.check(
                identifier=ident,
                bucket=bucket,
                max_requests=max_requests,
                window_seconds=window_seconds,
            )
        except RedisError:
            raise HTTPException(
                status_code=503,
                detail="Rate limit service unavailable",
            ) from None

        response.headers["X-RateLimit-Limit"] = str(max_requests)
        response.headers["X-RateLimit-Remaining"] = str(max(0, result.remaining))

        if not result.allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded",
                headers={
                    "X-RateLimit-Limit": str(max_requests),
                    "X-RateLimit-Remaining": "0",
                    "Retry-After": str(result.retry_after_sec),
                },
            )

    return _enforce
