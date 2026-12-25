"""Mock WhatsApp OTP provider restricted to local development."""

import structlog

from app.config import settings
from app.services.providers.whatsapp.base import BaseWhatsAppProvider

logger = structlog.get_logger()


class MockWhatsAppProvider(BaseWhatsAppProvider):
    def is_configured(self) -> bool:
        return settings.ENVIRONMENT == "development"

    async def send_otp(self, phone_e164: str, code: str) -> bool:
        if settings.ENVIRONMENT != "development":
            return False
        logger.info("whatsapp.mock_otp_dispatched", phone=phone_e164)
        return True
