"""Redis client configuration and readiness probe."""

from functools import lru_cache

import redis

from voiceguard.core.config import get_settings


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis:
    """Create and cache a Redis client configured with short readiness timeouts."""
    settings = get_settings()
    timeout = settings.readiness_check_timeout_seconds
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
    )


def check_redis_ready() -> bool:
    """Return True if Redis responds to PING."""
    client = get_redis_client()
    try:
        return bool(client.ping())
    except Exception:
        return False
