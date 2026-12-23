"""UTC-day question budgets shared across API workers."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import HTTPException

from app.config import settings
from app.core.redis import redis_client


async def reserve_question(bucket: Literal["demo", "aura"], *, turn_id=None, message="") -> None:
    limit = settings.YULLO_DEMO_DAILY_LIMIT if bucket == "demo" else settings.YULLO_AURA_DAILY_LIMIT
    if limit is None:
        return
    if limit == 0:
        raise HTTPException(503, "Questions are temporarily unavailable.")
    # Reserve before inference. Failed attempts can still incur provider charges.
    key = f"yullo:{bucket}:questions:{datetime.now(timezone.utc).date()}"
    if turn_id is not None:
        import hashlib
        marker = f"yullo:{bucket}:reservation:{turn_id}"
        digest = hashlib.sha256(message.encode()).hexdigest()
        try:
            result = await redis_client.redis.eval(_RESERVE_TURN, 2, key, marker, digest, limit)
        except Exception as exc:
            raise HTTPException(503, "Questions are temporarily unavailable.") from exc
        if result == -1:
            raise HTTPException(409, "This request ID was used for a different question.")
        if result == 0:
            raise HTTPException(429, "Daily question limit reached. Please try again tomorrow.")
        return
    count = await redis_client.increment(key)
    if count is None:
        raise HTTPException(503, "Questions are temporarily unavailable.")
    if count == 1:
        await redis_client.expire(key, 172800)
    if count > limit:
        raise HTTPException(429, "Daily question limit reached. Please try again tomorrow.")

# The reservation and budget counter must survive or fail together.
_RESERVE_TURN = """
local prior = redis.call('GET', KEYS[2])
if prior then
    if prior == ARGV[1] then return 1 else return -1 end
end
if tonumber(redis.call('GET', KEYS[1]) or '0') >= tonumber(ARGV[2]) then return 0 end
if redis.call('INCR', KEYS[1]) == 1 then redis.call('EXPIRE', KEYS[1], 172800) end
redis.call('SET', KEYS[2], ARGV[1], 'EX', 172800)
return 1
"""
