import redis

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    """Return the lazily initialized Redis client."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = redis.Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client


def check_redis() -> bool:
    """Return True if Redis responds to PING."""
    try:
        return bool(get_redis_client().ping())
    except Exception as exc:
        logger.warning("Redis health check failed: %s", type(exc).__name__)
        return False
