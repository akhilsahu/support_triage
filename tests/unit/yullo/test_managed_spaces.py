"""Regression checks that require no external accounts or model calls."""
from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException

from automation_management.be import providers
from automation_management.be.api import validate_sources
from automation_management.be.config import Config, authorized
from automation_management.be.models import Bot, Run
from automation_management.be.worker import queue


def test_management_is_opt_in_and_owner_scoped(monkeypatch):
    owner = uuid4()
    monkeypatch.setenv("YULLO_AUTOMATION_OWNER_ID", str(owner))
    monkeypatch.setenv("YULLO_AUTOMATION_ENABLED", "false")
    assert not authorized(owner)
    monkeypatch.setenv("YULLO_AUTOMATION_ENABLED", "true")
    assert authorized(owner)
    assert not authorized(uuid4())


@pytest.mark.parametrize(
    "url",
    [
        "https://ocw.mit.edu@other.example/courses/a/",
        "https://ocw.mit.edu/courses/../admin",
        "https://ocw.mit.edu/courses/test/?url=x",
        providers.SOURCES["fitness"]["Physical activity"],
        providers.SOURCES["education"]["Python"],
    ],
)
def test_reject_unapproved_or_duplicate_courses(url):
    with pytest.raises(HTTPException) as exc:
        validate_sources("education", ["Python", url])
    assert exc.value.status_code == 422


async def test_unchanged_fitness_page_exhausts_without_repeat(monkeypatch):
    source = (
        '<div class="sf-detail-body-wrapper"><p>' + "Sample movement lesson. " * 6 + "</p></div>"
    )
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=source))
    )
    monkeypatch.setattr(providers.httpx, "AsyncClient", lambda **kwargs: client)
    key = "Physical activity"
    text = key + " — " + ("Sample movement lesson. " * 6).strip()
    seen = providers.fingerprint(dict(url=providers.SOURCES["fitness"][key], text=text))
    assert await providers.discover("fitness", [key], {seen}) is None


async def test_quota_and_busy_checks_apply_to_manual_and_scheduled_runs():
    cfg = Config(
        instructions="Teach one idea.", daily_limit=1, sources=["Python"], timezone="Asia/Kolkata"
    )
    bot = Bot(id=uuid4(), config=cfg.model_dump(), active=True)
    db = Mock()
    now = datetime(2026, 1, 1, 22, tzinfo=UTC)
    db.scalar = AsyncMock(side_effect=[Run(state="queued"), None, 1, None, 1])
    for _ in range(2):
        with pytest.raises(HTTPException) as exc:
            await queue(db, bot, now, manual=True)
        assert exc.value.status_code == 409
    await queue(db, bot, now)
    assert bot.next_run.astimezone(UTC) == datetime(2026, 1, 2, 18, 30, tzinfo=UTC)
    db.add.assert_not_called()
