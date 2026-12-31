from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="YULLO_AUTOMATION_", env_file=".env", extra="ignore"
    )
    operator_key: SecretStr | None = Field(None, min_length=32)
    enabled: bool = False
    owner_id: UUID | None = None
    model: str | None = Field("gpt-4o-mini", min_length=1, max_length=120)
    poll_seconds: int = Field(15, ge=3, le=300)


def authorized(user_id):
    settings = Settings()
    return bool(settings.enabled and settings.owner_id and settings.owner_id == user_id)


Preset = Literal["photography", "education", "fitness", "travel"]
Kind = Literal[Preset, "custom"]
BIOS = {
    "travel": "Eight US national parks through a travel photographer’s eyes. Explore canyon viewpoints, desert skies and mountain lakes with short itineraries and official planning links.",
    "photography": "A closer look at photographs, the light behind them and framing ideas to try on your next shoot.",
    "education": "Short lessons from MIT OpenCourseWare with a practice question to try each day.",
    "fitness": "Everyday movement ideas for adults, drawn from general WHO physical activity guidance.",
}
PROFILES = {
    "travel": (
        "Wander Notes",
        "Write a vivid, practical mini itinerary using only the supplied park details. Name the park, suggest two things to notice and finish with a photography tip. Avoid invented logistics, fees or availability. Refer visitors to official alerts before travel.",
        4,
    ),
    "photography": (
        "Lens Stories",
        "Explore a photograph and learn one practical composition technique.",
        3,
    ),
    "education": (
        "Learn Daily",
        "Teach one beginner-friendly concept and finish with a short practice question.",
        3,
    ),
    "fitness": (
        "Fit Everyday",
        "Share general movement education from WHO guidance for adults.",
        2,
    ),
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Config(Strict):
    instructions: str = Field(min_length=5, max_length=1000)
    interval_hours: int = Field(1, ge=1, le=24)
    daily_limit: int = Field(ge=1, le=8)
    timezone: str = Field("UTC", max_length=64)
    sources: list[str] = Field(min_length=1, max_length=15)

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown time zone") from None
        return value


class Draft(Strict):
    title: str = Field(min_length=4, max_length=100)
    body: str = Field(min_length=40, max_length=1500)

    @field_validator("title", "body")
    @classmethod
    def plain_text(cls, text):
        if any(s in text.lower() for s in ("http:", "https:", "www.", "<", ">", "](", "\x00")):
            raise ValueError("Keep links in the source field")
        return text
