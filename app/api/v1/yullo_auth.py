"""
Yullo Unified Passwordless Auth Router (`/api/v1/yullo/auth/*`).
Supports Google OAuth, Phone OTP (E.164), and Email OTP.
Authenticates User/Account identity without implicitly creating public Spaces.
"""

from typing import Literal, Optional
from ipaddress import ip_address
import re
import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.google_identity import verify_google_id_token
import anyio
from app.models.user import User
from app.yullo.schemas.account import AccountProfileUpdate
from app.models.auth_identity import AuthIdentity
from app.models.space import Space
from app.services.auth.messagecentral_otp import issue_messagecentral_challenge, verify_messagecentral_challenge
from app.services.auth.otp_service import normalize_e164, issue_otp, verify_otp, discard_otp

from app.services.providers.whatsapp.otp import dispatch_otp_whatsapp, whatsapp_otp_available

logger = structlog.get_logger()
router = APIRouter(prefix="/yullo/auth", tags=["yullo-auth"])


# ── Pydantic Request Models ────────────────────────────────────────────────────

class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=1, max_length=8192)


class SendPhoneOtpRequest(BaseModel):
    phone: str
    country_code: Optional[str] = "+91"
    channel: Literal["sms", "whatsapp"] | None = None


class VerifyPhoneOtpRequest(BaseModel):
    phone: str
    code: str
    country_code: Optional[str] = "+91"
    channel: Optional[Literal["sms", "whatsapp"]] = None


class SendEmailOtpRequest(BaseModel):
    email: EmailStr


class VerifyEmailOtpRequest(BaseModel):
    email: EmailStr
    code: str


class AuthResponseData(BaseModel):
    is_new_user: bool
    user: dict
    csrf_token: str


# ── Helper: Set Auth Cookie & Return Response ──────────────────────────────────

from app.yullo.services.auth.session_service import create_yullo_session

async def _build_auth_response(user: User, response: Response, db: AsyncSession) -> AuthResponseData:
    """Generates a secure revocable session and sets HttpOnly cookie."""
    csrf_token = await create_yullo_session(db, user.id, response)
    
    is_new = not user.onboarding_completed
    return AuthResponseData(
        is_new_user=is_new,
        user=user.to_dict(),
        csrf_token=csrf_token
    )


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/check-handle")
async def check_handle(slug: str = Query(...), db: AsyncSession = Depends(get_db)):
    """
    Validates whether a handle is available for registration without exposing reserved lists.
    Returns {"available": bool, "reserved": bool, "reason": str|None}.
    """
    clean_slug = slug.strip().lower()
    if len(clean_slug) < 3:
        return {"available": False, "reserved": False, "reason": "too_short"}
    if len(clean_slug) > 50 or not re.fullmatch(r"[a-z0-9_-]+", clean_slug):
        return {"available": False, "reserved": False, "reason": "invalid_format"}

    from app.utils.reserved_slugs import is_reserved_slug
    if is_reserved_slug(clean_slug):
        return {"available": False, "reserved": True, "reason": "reserved"}

    try:
        res = await db.execute(select(Space).where(Space.slug == clean_slug))
        if res.scalars().first():
            return {"available": False, "reserved": False, "reason": "taken"}
    except Exception as err:
        logger.warning("yullo_auth.check_handle_db_error", error_type=type(err).__name__)
        raise HTTPException(503, "Link availability is temporarily unavailable") from None

    return {"available": True, "reserved": False, "reason": None}


@router.get("/providers")
async def auth_providers():
    return {
        "googleClientId": settings.YULLO_GOOGLE_CLIENT_ID or settings.GOOGLE_CLIENT_ID or None,
        "whatsappOtp": whatsapp_otp_available(),
    }


@router.post("/google", response_model=AuthResponseData)
async def google_auth(req: GoogleAuthRequest, response: Response, db: AsyncSession = Depends(get_db)):
    """Authenticates or registers a user via Google OAuth identity."""
    info = await anyio.to_thread.run_sync(
        verify_google_id_token, req.id_token,
        settings.YULLO_GOOGLE_CLIENT_ID or settings.GOOGLE_CLIENT_ID,
    )
    clean_email = info["email"].strip().lower()

    # 1. Lookup existing AuthIdentity for Google sub
    res = await db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == "google",
            AuthIdentity.provider_subject == info["sub"]
        )
    )
    identity = res.scalar_one_or_none()

    if identity:
        # Fetch existing user
        user_res = await db.execute(select(User).where(User.id == identity.user_id))
        user = user_res.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=400, detail="Account not found.")
        logger.info("yullo_auth.google_login_existing", user_id=str(user.id))
        return await _build_auth_response(user, response, db)

    # 2. Check if User with matching email already exists
    user_res = await db.execute(select(User).where(User.email == clean_email))
    user = user_res.scalar_one_or_none()

    if not user:
        # Create new User
        user = User(
            email=clean_email,
            full_name=info.get("name"),
            onboarding_completed=False,
        )
        db.add(user)
        await db.flush()
        logger.info("yullo_auth.user_created_google", user_id=str(user.id))

    # Link new AuthIdentity
    new_identity = AuthIdentity(
        user_id=user.id,
        provider="google",
        provider_subject=info["sub"],
    )
    db.add(new_identity)
    await db.commit()
    await db.refresh(user)

    return await _build_auth_response(user, response, db)


def _local_otp_debug(request: Request) -> bool:
    if settings.ENVIRONMENT != "development" or request.url.hostname not in ("localhost", "127.0.0.1", "::1"):
        return False
    from app.core.rate_limit import client_ip
    try:
        return ip_address(client_ip(request)).is_loopback
    except ValueError:
        return False


def _uses_messagecentral(phone: str, request: Request) -> bool:
    return (phone.startswith("+91") and settings.SMS_PROVIDER_INDIA.lower() == "messagecentral"
            and not _local_otp_debug(request))


@router.post("/phone/send-otp")
async def send_phone_otp(req: SendPhoneOtpRequest, request: Request):
    """Sends a 6-digit OTP code to the normalized E.164 phone number."""
    try:
        normalized_phone = normalize_e164(req.phone, req.country_code or "+91")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    channel = req.channel or ("whatsapp" if whatsapp_otp_available() else "sms")
    if channel == "whatsapp" and not whatsapp_otp_available():
        raise HTTPException(503, "WhatsApp codes are unavailable. Try SMS or email.")

    if channel == "sms" and _uses_messagecentral(normalized_phone, request):
        cooldown = await issue_messagecentral_challenge(normalized_phone)
        return {"ok": True, "phone_normalized": normalized_phone, "cooldown_seconds": cooldown, "channel": "sms"}

    try:
        code, cooldown = issue_otp(normalized_phone)
    except ValueError as err:
        raise HTTPException(status_code=429, detail=str(err)) from None

    local_debug = _local_otp_debug(request)
    if channel == "whatsapp":
        sent = await dispatch_otp_whatsapp(normalized_phone, code)
    else:
        from app.services.providers.sms.factory import dispatch_otp_sms
        sent = await dispatch_otp_sms(normalized_phone, code, app_name="yullo", allow_local_code=local_debug)
    if not sent:
        discard_otp(normalized_phone, code)
        raise HTTPException(503, "Could not send the verification code. Try again or choose a different sign-in method.")

    logger.info("yullo_auth.phone_otp_sent", channel=channel, local_debug=local_debug)
    res = {
        "ok": True,
        "phone_normalized": normalized_phone,
        "cooldown_seconds": cooldown,
        "channel": channel,
    }
    if local_debug and channel == "sms":
        res["dev_code"] = code
    return res


@router.post("/phone/verify-otp", response_model=AuthResponseData)
async def verify_phone_otp(req: VerifyPhoneOtpRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """Verifies a 6-digit phone OTP and signs in or registers the User account."""
    try:
        normalized_phone = normalize_e164(req.phone, req.country_code or "+91")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    code = req.code.strip()
    channel = req.channel or ("whatsapp" if whatsapp_otp_available() else "sms")
    # WhatsApp OTPs are always stored in otp_service; only SMS challenges use Message Central.
    valid = (await verify_messagecentral_challenge(normalized_phone, code)
             if channel == "sms" and _uses_messagecentral(normalized_phone, request)
             else verify_otp(normalized_phone, code))
    if not valid:
        raise HTTPException(status_code=400, detail="That code isn't correct. Try again.")

    # 1. Check if AuthIdentity exists for this phone number
    res = await db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == "phone",
            AuthIdentity.provider_subject == normalized_phone
        )
    )
    identity = res.scalar_one_or_none()

    if identity:
        user_res = await db.execute(select(User).where(User.id == identity.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            return await _build_auth_response(user, response, db)

    # 2. Check if User with phone exists
    user_res = await db.execute(select(User).where(User.phone == normalized_phone))
    user = user_res.scalar_one_or_none()

    if not user:
        user = User(
            phone=normalized_phone,
            onboarding_completed=False,
        )
        db.add(user)
        await db.flush()

    new_identity = AuthIdentity(
        user_id=user.id,
        provider="phone",
        provider_subject=normalized_phone,
    )
    db.add(new_identity)
    await db.commit()
    await db.refresh(user)

    return await _build_auth_response(user, response, db)


@router.post("/email/send-otp")
async def send_email_otp(req: SendEmailOtpRequest, request: Request):
    """Sends a 6-digit OTP code to the requested email address."""
    clean_email = req.email.strip().lower()
    try:
        code, cooldown = issue_otp(clean_email)
        from app.services.providers.email.smtp_sender import dispatch_otp_email
        local_debug = _local_otp_debug(request)
        sent = await dispatch_otp_email(clean_email, code, app_name="yullo", allow_local_code=local_debug)
        if not sent:
            discard_otp(clean_email, code)
            raise HTTPException(503, "Could not send the verification code. Try again or choose a different sign-in method.")

        logger.info("yullo_auth.email_otp_sent", local_debug=local_debug)
        res = {
            "ok": True,
            "email": clean_email,
            "cooldown_seconds": cooldown,
        }
        if local_debug:
            res["dev_code"] = code
        return res
    except ValueError as err:
        raise HTTPException(status_code=429, detail=str(err))


@router.post("/email/verify-otp", response_model=AuthResponseData)
async def verify_email_otp(req: VerifyEmailOtpRequest, response: Response, db: AsyncSession = Depends(get_db)):
    """Verifies a 6-digit email OTP and signs in or registers the User account."""
    clean_email = req.email.strip().lower()

    valid = verify_otp(clean_email, req.code.strip())
    if not valid:
        raise HTTPException(status_code=400, detail="That code isn't correct. Try again.")

    # 1. Check if AuthIdentity exists for this email
    res = await db.execute(
        select(AuthIdentity).where(
            AuthIdentity.provider == "email",
            AuthIdentity.provider_subject == clean_email
        )
    )
    identity = res.scalar_one_or_none()

    if identity:
        user_res = await db.execute(select(User).where(User.id == identity.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            return await _build_auth_response(user, response, db)

    # 2. Check if User with email exists
    user_res = await db.execute(select(User).where(User.email == clean_email))
    user = user_res.scalar_one_or_none()

    if not user:
        user = User(
            email=clean_email,
            onboarding_completed=False,
        )
        db.add(user)
        await db.flush()

    new_identity = AuthIdentity(
        user_id=user.id,
        provider="email",
        provider_subject=clean_email,
    )
    db.add(new_identity)
    await db.commit()
    await db.refresh(user)

    return await _build_auth_response(user, response, db)


from app.core.auth import current_user

@router.get("/me")
async def get_current_user_me(
    request: Request,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db)
):
    """Returns the current user details, app preferences, and re-issues a CSRF token for the session."""
    from app.yullo.services.auth.session_service import resolve_yullo_session
    from app.models.yullo_user_preference import YulloUserPreference
    
    result = await resolve_yullo_session(db, request)
    if not result:
        raise HTTPException(status_code=401)
        
    _, session = result
    
    stmt = select(YulloUserPreference).where(YulloUserPreference.user_id == user.id)
    pref_res = await db.execute(stmt)
    preference = pref_res.scalar_one_or_none()
    app_theme = preference.app_theme if preference else "system"
    
    import secrets
    from app.yullo.services.auth.session_service import _hash_token
    new_csrf_token = secrets.token_hex(32)
    session.csrf_hash = _hash_token(new_csrf_token)
    await db.commit()
    
    return {
        "user": user.to_dict(),
        "preference": {"appTheme": app_theme},
        "csrf_token": new_csrf_token
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    """Revokes the current session and clears the cookie."""
    from app.yullo.services.auth.session_service import revoke_yullo_session
    await revoke_yullo_session(db, request, response)
    return {"ok": True}


@router.post("/onboarding/reset")
async def reset_onboarding_status(
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """Reset only the authenticated account's onboarding flag, retaining its Spaces."""
    user.onboarding_completed = False
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    logger.info("yullo_auth.onboarding_reset", user_id=str(user.id))
    return {"onboarding_completed": False}


@router.get("/profile")
async def read_account_profile(response: Response, user: User = Depends(current_user)):
    from app.yullo.services.auth.account_service import profile_payload
    response.headers["Cache-Control"] = "no-store"
    return profile_payload(user)


@router.patch("/profile")
async def update_account_profile(
    payload: AccountProfileUpdate,
    response: Response,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.yullo.services.auth.account_service import update_profile
    response.headers["Cache-Control"] = "no-store"
    return await update_profile(db, user_id=user.id, data=payload)
