import os

from dotenv import load_dotenv

load_dotenv()


def redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://localhost:6379/0")


def rate_limit_key_prefix() -> str:
    return os.getenv("RATE_LIMIT_KEY_PREFIX", "rl:")


def use_x_forwarded_for() -> bool:
    return os.getenv("RATE_LIMIT_USE_X_FORWARDED_FOR", "false").lower() in (
        "1",
        "true",
        "yes",
    )
