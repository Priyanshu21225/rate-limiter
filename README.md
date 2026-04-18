# Redis sliding-window rate limiter (FastAPI)

A small FastAPI service that enforces per-client **sliding window** limits using **Redis sorted sets** and an **atomic Lua script**. Limits are shared across app instances via Redis.

## Features

- Sliding window log (ZSET): trim old entries, count, optionally record the current request — all in one Lua script for correctness under concurrency
- Async Redis (`redis.asyncio`) so requests do not block the event loop
- Per-route limits via FastAPI dependencies and named **buckets** (so different routes do not share the same counter)
- Standard response headers: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `Retry-After` on `429`
- Optional client id from `X-Forwarded-For` (first hop) when running behind a **trusted** reverse proxy

## Requirements

- Python 3.10+
- Docker (optional, for running Redis locally)

## Quick start

### 1. Clone and install

```bash
git clone <your-repo-url>
cd Rate Limiter
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
```

### 2. Start Redis

Using Docker Compose (from the project root):

```bash
docker compose up -d
```

Or a one-off container:

```bash
docker run -d --name redis -p 6379:6379 redis:7-alpine
```

### 3. Configure environment

```bash
copy .env.example .env          # Windows
# cp .env.example .env          # Linux / macOS
```

Edit `.env` if your Redis URL or key prefix differs. Defaults assume `redis://localhost:6379/0`.

### 4. Run the API

```bash
set PYTHONPATH=.                # Windows CMD
# $env:PYTHONPATH="."           # Windows PowerShell
# export PYTHONPATH=.           # Linux / macOS

uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for interactive OpenAPI docs.

## Configuration

| Variable | Description |
|----------|-------------|
| `REDIS_URL` | Redis connection URL (default: `redis://localhost:6379/0`) |
| `RATE_LIMIT_KEY_PREFIX` | Prefix for all rate-limit keys (default: `rl:`) |
| `RATE_LIMIT_USE_X_FORWARDED_FOR` | If `true`, use the first hop in `X-Forwarded-For` as the client id. Only enable behind a proxy you trust; clients can spoof this header if the app is exposed directly. |

## HTTP behavior

- Successful responses that pass the limit include `X-RateLimit-Limit` and `X-RateLimit-Remaining`.
- When the limit is exceeded, the API returns **429** with `{"detail":"Rate limit exceeded"}` and headers including `Retry-After` (seconds).
- If Redis is unavailable, rate limiting cannot be enforced: the API returns **503** with `{"detail":"Rate limit service unavailable"}` (fail closed).

## Example routes

| Path | Limit | Notes |
|------|--------|--------|
| `GET /` | None | Welcome |
| `GET /health` | None | Liveness probe |
| `GET /limited` | 10 per 60 seconds | Per client id + bucket `limited` |
| `GET /strict` | 3 per 10 seconds | Per client id + bucket `strict` |

Client id defaults to the socket IP (`request.client.host`). With `RATE_LIMIT_USE_X_FORWARDED_FOR=true`, it uses the first address in `X-Forwarded-For`.

### Try the limiter

Rapidly hit `/strict` more than three times; you should see **200** then **429**:

```bash
curl -i http://127.0.0.1:8000/strict
```

Repeat several times within a few seconds, or loop in PowerShell:

```powershell
1..6 | ForEach-Object { Invoke-WebRequest -Uri "http://127.0.0.1:8000/strict" -UseBasicParsing }
```

## Development

Run tests (integration tests need Redis on `127.0.0.1:6379`; they are skipped if Redis is unreachable):

```bash
set PYTHONPATH=.
pytest
```

## Project layout

```
app/
  main.py        # FastAPI app, routes, lifespan (Redis + limiter)
  rate_limit.py  # SlidingWindowRateLimiter + Lua script
  deps.py        # rate_limit() dependency factory, client identifier
  config.py      # Environment loading
tests/           # Pytest suite
docker-compose.yml
requirements.txt
.env.example
```

## License

Add a `LICENSE` file in the repository if you publish this project publicly.
