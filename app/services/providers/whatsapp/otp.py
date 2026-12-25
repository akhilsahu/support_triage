"""Compatibility façade for WhatsApp OTP callers."""

from app.services.providers.whatsapp.factory import (
    dispatch_otp_whatsapp,
    get_whatsapp_provider,
    whatsapp_otp_available,
)

__all__ = [
    "dispatch_otp_whatsapp",
    "get_whatsapp_provider",
    "whatsapp_otp_available",
]
