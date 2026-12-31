"""Run separately with python -m automation_management.be.worker."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.services.persistence.identity import get_identity

from .config import Config, Settings
from .generate import compose
from .models import Bot, Run
from .providers import description_source, discover, fingerprint

log = logging.getLogger(__name__)


def eligible_bots():
    return (
        select(Bot)
        .join(Space, Space.id == Bot.id)
        .where(
            Space.owner_user_id == Bot.owner_id,
            Space.product == "yullo",
            Space.active.is_(True),
            Space.status != "archived",
            select(YulloSpace.space_id).where(
                YulloSpace.space_id == Bot.id, YulloSpace.parent_space_id.is_(None)
            ).correlate(Bot).exists(),
        )
    )


def owned(owner):
    return eligible_bots().where(Bot.owner_id == owner)


async def queue(db, bot, now, manual=False):
    # Caller holds the bot lock, including during quota and in-flight checks.
    cfg = Config.model_validate(bot.config)
    if not bot.active:
        raise HTTPException(409, "Resume the bot first.")
    busy = await db.scalar(
        select(Run).where(Run.bot_id == bot.id, Run.state.in_(("queued", "running")))
    )
    if busy:
        if busy.state == "running" and busy.started < now - timedelta(minutes=5):
            busy.state, busy.message, busy.finished = "failed", "Worker interrupted", now
            await db.flush()
        else:
            if manual:
                raise HTTPException(409, "A run is already in progress.")
            return
    start = now.astimezone(ZoneInfo(cfg.timezone)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    count = await db.scalar(
        select(func.count())
        .select_from(Run)
        .where(Run.bot_id == bot.id, Run.finished >= start, Run.draft.is_not(None))
    )
    if count >= cfg.daily_limit:
        if manual:
            raise HTTPException(409, "Daily draft limit reached.")
        bot.next_run = start + timedelta(days=1)
        return
    bot.next_run = now + timedelta(hours=cfg.interval_hours)
    db.add(Run(bot_id=bot.id))


async def tick(owner, *, bot_id=None):
    if not Settings().enabled or not owner:
        return
    eligible = owned(owner).where(Bot.active)
    if bot_id is not None:
        eligible = eligible.where(Bot.id == bot_id)
    now = datetime.now(UTC)
    async with AsyncSessionLocal.begin() as db:
        for bot in await db.scalars(
            eligible.where(Bot.next_run <= now).with_for_update(of=Bot, skip_locked=True)
        ):
            await queue(db, bot, now)
    async with AsyncSessionLocal.begin() as db:
        run = await db.scalar(
            select(Run)
            .where(
                Run.bot_id.in_(eligible.with_only_columns(Bot.id)),
                Run.state == "queued",
            )
            .order_by(Run.created)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not run:
            return
        bot = await db.get(Bot, run.bot_id)
        custom = bot.kind == "custom"
        if custom:
            identity = await get_identity(db, bot.id, owner)
        run.state, run.started = "running", now
        seen = set(
            await db.scalars(
                select(Run.fingerprint).where(Run.bot_id == bot.id, Run.fingerprint.is_not(None))
            )
        )
        used = (
            set(
                await db.scalars(
                    select(Run.evidence["url"].astext).where(
                        Run.bot_id == bot.id, Run.fingerprint.is_not(None)
                    )
                )
            )
            if bot.kind == "education"
            else set()
        )
    # External I/O never holds an open transaction.
    state, message = "skipped", "No new material"
    values = {}
    try:
        async with asyncio.timeout(150):
            if custom:
                found = description_source(identity, seen)
            else:
                found = await discover(bot.kind, Config.model_validate(bot.config).sources, seen, used)
            if found:
                item, image = found
                draft, model, tokens, cost = await compose(
                    bot.kind, bot.config["instructions"], item, image
                )
                values = dict(
                    evidence={**item, "estimated_usd": cost},
                    fingerprint=fingerprint(item),
                    draft=draft,
                    model=model,
                    tokens=tokens,
                )
                state, message = "review", None
    except Exception as exc:
        state = "failed"
        message = (
            "AI unavailable or invalid draft"
            if isinstance(exc, RuntimeError)
            else "Could not process source"
        )
        log.warning(
            "automation.run_failed", extra={"run_id": str(run.id), "reason": type(exc).__name__}
        )
    async with AsyncSessionLocal.begin() as db:
        current = await db.scalar(owned(owner).where(Bot.id == bot.id).with_for_update(of=Bot))
        saved = await db.get(Run, run.id, with_for_update=True)
        if not saved or saved.state != "running":
            return
        if (
            not current
            or not current.active
            or current.revision != bot.revision
            or not Settings().enabled
        ):
            state, message, values = "skipped", "Bot changed during run", {}
        for key, value in values.items():
            setattr(saved, key, value)
        saved.state, saved.message, saved.finished = state, message, datetime.now(UTC)
        log.info("automation.run_finished", extra={"run_id": str(run.id), "state": state})


async def pending_owners():
    # Select work only. Each tick repeats the ownership checks before reading or writing.
    queued = select(Run.id).where(Run.bot_id == Bot.id, Run.state == "queued").exists()
    async with AsyncSessionLocal() as db:
        return list(await db.scalars(
            eligible_bots().with_only_columns(Bot.owner_id)
            .where(Bot.active, (Bot.next_run <= datetime.now(UTC)) | queued).distinct()
        ))


async def main():
    while True:
        settings = Settings()
        if not settings.enabled or not settings.owner_id:
            raise SystemExit("Managed Spaces disabled or missing operator")
        try:
            for owner in await pending_owners():
                try:
                    await tick(owner)
                except Exception as exc:
                    log.error("automation.owner_tick_failed", extra={"reason": type(exc).__name__})
        except Exception as exc:
            log.error("automation.tick_failed", extra={"reason": type(exc).__name__})
        await asyncio.sleep(settings.poll_seconds)


if __name__ == "__main__":
    asyncio.run(main())
