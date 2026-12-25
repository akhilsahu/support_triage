"""Cross-worker cooldown and single-use challenges for Yullo's Indian SMS login."""
import hashlib
import time

from fastapi import HTTPException
from redis.exceptions import LockError, RedisError

from app.core.redis import redis_client
from app.services.providers.sms.messagecentral import (
    MessageCentralUnavailable,
    send_messagecentral_otp,
    verify_messagecentral_otp,
)

TTL_SECONDS = 300
RESEND_SECONDS = 30
MAX_ATTEMPTS = 5


def _challenge(phone: str):
    client = redis_client.redis
    if client is None:
        raise HTTPException(503, "SMS verification is unavailable. Try again or use email.")
    key = "yullo:phone-otp:messagecentral:" + hashlib.sha256(phone.encode()).hexdigest()
    return client, key


async def issue_messagecentral_challenge(phone: str) -> int:
    client, key = _challenge(phone)
    try:
        async with client.lock(key + ":lock", timeout=30, blocking_timeout=1):
            remaining = float(await client.hget(key, "resend_at") or 0) - time.time()
            if remaining > 0:
                raise HTTPException(429, f"Please wait {int(remaining) + 1} seconds before requesting a new code.")
            verification_id = await send_messagecentral_otp(phone)
            async with client.pipeline() as pipeline:
                pipeline.hset(key, mapping={
                    "verification_id": verification_id, "resend_at": time.time() + RESEND_SECONDS, "attempts": 0,
                })
                pipeline.expire(key, TTL_SECONDS)
                await pipeline.execute()
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    except LockError:
        raise HTTPException(429, "A verification request is in progress. Try again shortly.") from None
    except (RedisError, MessageCentralUnavailable):
        raise HTTPException(503, "Could not send the SMS code. Try again or use email.") from None
    return RESEND_SECONDS


async def verify_messagecentral_challenge(phone: str, code: str) -> bool:
    client, key = _challenge(phone)
    try:
        async with client.lock(key + ":lock", timeout=30, blocking_timeout=1):
            verification_id = await client.hget(key, "verification_id")
            if not verification_id:
                return False
            if int(await client.hget(key, "attempts") or 0) >= MAX_ATTEMPTS:
                raise HTTPException(429, "Too many attempts. Request a new verification code.")
            await client.hincrby(key, "attempts")
            if isinstance(verification_id, bytes):
                verification_id = verification_id.decode()
            if not await verify_messagecentral_otp(verification_id, code):
                return False
            # The original challenge may have expired while waiting on the provider.
            return bool(await client.delete(key))
    except LockError:
        raise HTTPException(429, "A verification request is in progress. Try again shortly.") from None
    except (RedisError, MessageCentralUnavailable):
        raise HTTPException(503, "SMS verification is unavailable. Try again or use email.") from None
