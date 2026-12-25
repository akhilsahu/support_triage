"""Message Central VerifyNow transport. Never log request URLs or response bodies."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

import anyio
import structlog

from app.config import settings

logger = structlog.get_logger()
BASE_URL = "https://cpaas.messagecentral.com"


class MessageCentralUnavailable(Exception):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _request(path: str, method: str, params: dict) -> dict:
    if not settings.MESSAGECENTRAL_CUSTOMER_ID or not settings.MESSAGECENTRAL_AUTH_TOKEN:
        raise MessageCentralUnavailable()
    request = Request(
        f"{BASE_URL}{path}?{urlencode(params)}",
        method=method,
        headers={"authToken": settings.MESSAGECENTRAL_AUTH_TOKEN, "Accept": "application/json"},
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=12) as response:
            reply = json.load(response)
    except HTTPError as error:
        logger.warning("sms.messagecentral_http_error", status=error.code)
        # VerifyNow rejects invalid or expired codes with a typed response.
        if error.code in (400, 422):
            try:
                reply = json.load(error)
            except (ValueError, OSError):
                raise MessageCentralUnavailable() from None
            finally:
                error.close()
        else:
            error.close()
            raise MessageCentralUnavailable() from None
    except (URLError, TimeoutError, ValueError, OSError) as error:
        logger.warning("sms.messagecentral_failed", error_type=type(error).__name__)
        raise MessageCentralUnavailable() from None
    if not isinstance(reply, dict):
        raise MessageCentralUnavailable()
    return reply


async def send_messagecentral_otp(phone: str) -> str:
    if not re.fullmatch(r"\+91[6-9]\d{9}", phone):
        raise ValueError("Enter a valid Indian mobile number.")
    reply = await anyio.to_thread.run_sync(_request, "/verification/v3/send", "POST", {
        "countryCode": "91", "mobileNumber": phone[3:], "customerId": settings.MESSAGECENTRAL_CUSTOMER_ID,
        "flowType": "SMS", "type": "OTP", "otpLength": "6",
    })
    data = reply.get("data")
    verification_id = str(data.get("verificationId", "")) if isinstance(data, dict) else ""
    if reply.get("responseCode") != 200 or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", verification_id):
        raise MessageCentralUnavailable()
    return verification_id


async def verify_messagecentral_otp(verification_id: str, code: str) -> bool:
    if not re.fullmatch(r"\d{6}", code):
        return False
    reply = await anyio.to_thread.run_sync(_request, "/verification/v3/validateOtp", "GET", {
        "verificationId": verification_id, "code": code, "customerId": settings.MESSAGECENTRAL_CUSTOMER_ID,
        "flowType": "SMS",
    })
    if reply.get("responseCode") in (700, 702, 703, 705, 800):
        return False
    if reply.get("responseCode") != 200:
        raise MessageCentralUnavailable()
    data = reply.get("data")
    return (isinstance(data, dict) and data.get("verificationStatus") == "VERIFICATION_COMPLETED"
            and str(data.get("verificationId")) == verification_id)
