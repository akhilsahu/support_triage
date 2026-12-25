"""WhatsApp OTP provider factory and dispatch entry points."""

import structlog

from app.config import settings
from app.services.providers.whatsapp.base import BaseWhatsAppProvider
from app.services.providers.whatsapp.meta import MetaWhatsAppProvider
from app.services.providers.whatsapp.mock import MockWhatsAppProvider

logger = structlog.get_logger()


def get_whatsapp_provider(app_name: str = "yullo") -> BaseWhatsAppProvider:
    """Select the configured WhatsApp OTP provider for the requested app context."""
    provider_type = (settings.WHATSAPP_PROVIDER or "meta").strip().lower()
    if provider_type == "mock":
        return MockWhatsAppProvider()

    # Keep app-specific credentials isolated while keeping MetaWhatsAppProvider generic.
    app_key = app_name.strip().lower()
    if app_key == "yullo":
        return MetaWhatsAppProvider(
            access_token=settings.YULLO_WHATSAPP_ACCESS_TOKEN,
            phone_number_id=settings.YULLO_WHATSAPP_PHONE_NUMBER_ID,
            template_name=settings.YULLO_WHATSAPP_OTP_TEMPLATE,
            language_code=settings.YULLO_WHATSAPP_OTP_LANGUAGE,
        )

    return MetaWhatsAppProvider(
        access_token=None,
        phone_number_id=None,
        template_name=None,
    )


def whatsapp_otp_available(app_name: str = "yullo") -> bool:
    """Return True when the active WhatsApp provider is configured for this app."""
    return get_whatsapp_provider(app_name).is_configured()


async def dispatch_otp_whatsapp(
    phone_e164: str,
    code: str,
    app_name: str = "yullo",
    *,
    allow_local_code: bool = False,
) -> bool:
    """Dispatch a 6-digit OTP through the active WhatsApp provider."""
    local_debug = settings.ENVIRONMENT == "development" and allow_local_code
    provider = MockWhatsAppProvider() if local_debug else get_whatsapp_provider(app_name)
    if not provider.is_configured():
        logger.warning("whatsapp.otp_unconfigured", app=app_name)
        return False
    return await provider.send_otp(phone_e164, code)
