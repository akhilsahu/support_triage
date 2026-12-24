"""Aggregate successful QR opens by UTC day without storing visitor data."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from redis.exceptions import RedisError

from app.core.redis import redis_client

logger = logging.getLogger(__name__)


async def qr_opens(space_id: UUID, *, record: bool = False) -> int | None:
    client = redis_client.redis
    if client is None:
        return None
    today = datetime.now(timezone.utc).date()
    prefix = f"yullo:qr:{space_id}:"
    try:
        async with asyncio.timeout(0.5):
            if record:
                key = prefix + today.isoformat()
                async with client.pipeline() as pipe:
                    pipe.incr(key)
                    pipe.expire(key, 31 * 86400)
                    return (await pipe.execute())[0]
            keys = [prefix + (today - timedelta(days=i)).isoformat() for i in range(30)]
            return sum(int(value or 0) for value in await client.mget(keys))
    except (TimeoutError, RedisError, ValueError):
        logger.warning("yullo.qr.metrics_unavailable", extra={"space_id": str(space_id)})
        return None
