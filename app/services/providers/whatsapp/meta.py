"""Meta WhatsApp Cloud API provider for approved authentication templates."""

import httpx
import structlog

from app.services.providers.whatsapp.base import BaseWhatsAppProvider

logger = structlog.get_logger()

META_GRAPH_BASE_URL = "https://graph.facebook.com/v21.0"


class MetaWhatsAppProvider(BaseWhatsAppProvider):
    """Generic Meta Cloud API sender configured per app via constructor arguments."""

    def __init__(
        self,
        *,
        access_token: str | None,
        phone_number_id: str | None,
        template_name: str | None,
        language_code: str = "en_US",
        timeout_seconds: float = 15.0,
    ) -> None:
        self._access_token = (access_token or "").strip()
        self._phone_number_id = (phone_number_id or "").strip()
        self._template_name = (template_name or "").strip()
        self._language_code = (language_code or "en_US").strip()
        self._timeout_seconds = timeout_seconds

    def is_configured(self) -> bool:
        return bool(
            self._access_token
            and self._phone_number_id.isdigit()
            and self._template_name
        )

    async def send_otp(self, phone_e164: str, code: str) -> bool:
        if not self.is_configured():
            logger.warning("whatsapp.meta_unconfigured")
            return False

        # Meta expects digits only without leading '+', e.g. 919876543210.
        recipient = "".join(ch for ch in phone_e164 if ch.isdigit())
        if not recipient:
            logger.warning("whatsapp.meta_invalid_recipient")
            return False

        # Copy-code authentication templates require the code in both body and button index 0.
        parameter = {"type": "text", "text": code}
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "template",
            "template": {
                "name": self._template_name,
                "language": {"code": self._language_code},
                "components": [
                    {"type": "body", "parameters": [parameter]},
                    {"type": "button", "sub_type": "url", "index": "0", "parameters": [parameter]},
                ],
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(
                    f"{META_GRAPH_BASE_URL}/{self._phone_number_id}/messages",
                    headers={"Authorization": f"Bearer {self._access_token}"},
                    json=payload,
                )
            if response.is_success:
                data = response.json()
                messages = data.get("messages") or []
                if messages and messages[0].get("id"):
                    logger.info(
                        "whatsapp.otp_dispatched",
                        provider="meta",
                        template=self._template_name,
                        language=self._language_code,
                    )
                    return True

            # Log only safe metadata — never tokens, OTP codes, phone numbers, or raw bodies.
            error_code = None
            try:
                err = response.json().get("error") or {}
                error_code = err.get("code")
            except (ValueError, AttributeError):
                pass
            logger.warning(
                "whatsapp.otp_rejected",
                provider="meta",
                status=response.status_code,
                error_code=error_code,
            )
        except (httpx.HTTPError, ValueError, AttributeError, TypeError) as error:
            logger.warning(
                "whatsapp.otp_failed",
                provider="meta",
                error_type=type(error).__name__,
            )
        return False
