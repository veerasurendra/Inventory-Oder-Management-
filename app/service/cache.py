from __future__ import annotations

import json
import logging
from typing import Any

try:
    from redis import Redis
except ModuleNotFoundError:
    Redis = None

from app.core.config import settings


logger = logging.getLogger(__name__)
_redis_client = None


def get_redis_client():
    global _redis_client

    if Redis is None or not settings.REDIS_URL:
        return None

    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )

    return _redis_client


def get_json(key: str) -> Any | None:
    client = get_redis_client()

    if client is None:
        return None

    try:
        value = client.get(key)
    except Exception:
        logger.exception("Redis read failed for key %s", key)
        return None

    if value is None:
        return None

    if not isinstance(value, (str, bytes, bytearray)):
        logger.error("Redis returned an unsupported value type for key %s", key)
        return None

    return json.loads(value)


def set_json(
    key: str,
    value: Any,
    ttl_seconds: int | None = None,
) -> None:
    client = get_redis_client()

    if client is None:
        return

    try:
        client.setex(
            key,
            ttl_seconds or settings.CACHE_TTL_SECONDS,
            json.dumps(value),
        )
    except (TypeError, Exception):
        logger.exception("Redis write failed for key %s", key)


def delete_pattern(pattern: str) -> None:
    client = get_redis_client()

    if client is None:
        return

    try:
        keys = list(client.scan_iter(match=pattern))
        if keys:
            client.delete(*keys)
    except Exception:
        logger.exception(
            "Redis delete failed for pattern %s",
            pattern,
        )


def invalidate_catalog_cache() -> None:
    delete_pattern("categories:*")
    delete_pattern("products:*")
    delete_pattern("dashboard:*")
