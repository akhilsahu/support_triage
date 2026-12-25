"""Send a Yullo authentication code through an approved Meta template."""
import httpx
import structlog

from app.config import settings

logger = structlog.get_logger()


def whatsapp_otp_available() -> bool:
    return bool(
        settings.YULLO_WHATSAPP_ACCESS_TOKEN
        and (settings.YULLO_WHATSAPP_PHONE_NUMBER_ID or '').isdigit()
        and settings.YULLO_WHATSAPP_OTP_TEMPLATE
    )


async def dispatch_otp_whatsapp(phone_e164: str, code: str) -> bool:
    if not whatsapp_otp_available():
        return False
    parameter = {"type": "text", "text": code}
    payload = {
        "messaging_product": "whatsapp",
        "to": phone_e164.lstrip("+"),
        "type": "template",
        "template": {
            "name": settings.YULLO_WHATSAPP_OTP_TEMPLATE,
            "language": {"code": settings.YULLO_WHATSAPP_OTP_LANGUAGE},
            "components": [
                {"type": "body", "parameters": [parameter]},
                {"type": "button", "sub_type": "url", "index": "0", "parameters": [parameter]},
            ],
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"https://graph.facebook.com/v21.0/{settings.YULLO_WHATSAPP_PHONE_NUMBER_ID}/messages",
                headers={"Authorization": f"Bearer {settings.YULLO_WHATSAPP_ACCESS_TOKEN}"},
                json=payload,
            )
        if response.is_success:
            messages = response.json().get("messages") or []
            if messages and messages[0].get("id"):
                return True
        logger.warning("whatsapp.otp_rejected", status=response.status_code)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError) as error:
        logger.warning("whatsapp.otp_failed", error_type=type(error).__name__)
    return False
