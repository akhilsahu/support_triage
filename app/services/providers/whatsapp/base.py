"""Abstract base interface for pluggable WhatsApp OTP providers."""

from abc import ABC, abstractmethod


class BaseWhatsAppProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when the provider has all required credentials/settings."""

    @abstractmethod
    async def send_otp(self, phone_e164: str, code: str) -> bool:
        """Dispatch a one-time verification code to a normalized E.164 phone number."""
