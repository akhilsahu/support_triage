"""Only this boundary writes to Yullo. Publication requires explicit review."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select

from app.models.space import Space
from app.models.user import User
from app.models.yullo_space import YulloSpace
from app.yullo.schemas.beacon import BeaconSettings, BeaconUpdate
from app.yullo.schemas.forms.identity import IdentityFormUpdate
from app.yullo.services.persistence.identity import update_identity
from app.yullo.services.sources.contracts import TextSourceInput
from app.yullo.services.sources.service import SourceService
from app.yullo.services.spaces.beacon import save_beacon
from app.yullo.services.spaces.creation import create_or_resolve_yullo_space
from app.yullo.services.spaces.handles import validate_handle_format_and_availability
from app.yullo.services.spaces.hierarchy import lock_hierarchy
from app.yullo.services.spaces.publication import publish_space

from .config import BIOS, PROFILES, Config, Draft
from .models import Bot
from .profiles import setup_profile
from .providers import SOURCES

log = logging.getLogger(__name__)


async def new_space(db, owner, kind, name, slug, description, parent=None, *, purpose="creator", **fields):
    await lock_hierarchy(db, owner)
    valid = await validate_handle_format_and_availability(db, slug, owner)
    if not valid["valid"] or await db.scalar(select(Space.id).where(Space.slug == slug)):
        raise HTTPException(409, "Handle unavailable. Choose another handle.")
    created = await create_or_resolve_yullo_space(
        db,
        owner_user_id=owner,
        slug=slug,
        title=name,
        purpose=purpose,
        current_step="managed",
        parent_space_id=parent,
        space_type="posting" if parent else "space",
    )
    if kind == "custom" and not parent:
        # The blank Space receives its identity from save_form, without preset defaults.
        return created.space.id
    await update_identity(
        db,
        created.space.id,
        owner,
        IdentityFormUpdate(
            expected_revision=created.yullo_space.context_version,
            description=description,
            category=kind.title(),
            presence="online",
            generate_missing_category=False,
            **fields,
        ),
    )
    return created.space.id


async def provision_custom(db, owner, form):
    space_id = await new_space(
        db, owner, "custom", form.display_name, form.handle, "", purpose=form.purpose.value
    )
    return await register(db, owner, space_id, "custom", custom_config())


def custom_config():
    return Config(
        instructions="Write a useful introduction based only on the supplied Space description.",
        daily_limit=1,
        sources=["Space description"],
    )


async def provision(db, owner, kind, handle):
    name, instructions, limit = PROFILES[kind]
    config = Config(instructions=instructions, daily_limit=limit, sources=list(SOURCES[kind]))
    space_id = await new_space(
        db,
        owner,
        kind,
        name,
        handle,
        BIOS[kind],
        aura_instructions="Explain published posts using available Space evidence. " + instructions,
    )
    return await register(db, owner, space_id, kind, config)


async def register(db, owner, space_id, kind, config):
    bot = Bot(id=space_id, owner_id=owner, kind=kind, config=config.model_dump())
    db.add(bot)
    await db.flush()
    parent = await db.get(YulloSpace, bot.id)
    jobs = [] if kind == "custom" else await setup_profile(db, bot, parent.context_version)
    account = await db.get(User, owner, with_for_update=True)
    account.onboarding_completed = True
    return bot, jobs


async def publish(db, bot, run, expected_parent_revision):
    await lock_hierarchy(db, bot.owner_id)
    parent = await db.scalar(
        select(YulloSpace).where(YulloSpace.space_id == bot.id).with_for_update()
    )
    if parent.parent_space_id or parent.context_version != expected_parent_revision:
        raise HTTPException(409, "Profile changed. Refresh before publishing.")
    post = Draft.model_validate(run.draft)
    source = run.evidence
    description = f"AI-managed · {source['credit']}\n\n{post.body}\n\nSource: {source['url']}"
    post_id = await new_space(
        db,
        bot.owner_id,
        bot.kind,
        post.title,
        "post-" + run.id.hex,
        description,
        parent=bot.id,
        logo_url=source.get("image"),
        website=source["url"],
    )
    jobs = []
    for sid in (bot.id, post_id):
        accepted = await SourceService().accept_source(
            db,
            user_id=bot.owner_id,
            space_id=sid,
            command=TextSourceInput(title=post.title, text=description),
            idempotency_key=run.id,
        )
        jobs.append(accepted.job_id)
        await publish_space(db, space_id=sid, owner_user_id=bot.owner_id)
    run.state, run.post_id = "published", post_id
    await db.flush()
    # save_beacon commits the post, review, both ingestion outbox entries and Beacon together.
    await save_beacon(
        db,
        bot.owner_id,
        post_id,
        BeaconUpdate(
            expected_revision=0,
            config=BeaconSettings(
                reach="worldwide", expires_at=datetime.now(UTC) + timedelta(hours=24)
            ),
        ),
    )
    return jobs


_local_ingestion = asyncio.Lock()


async def dispatch(jobs):
    # First-use embedded Chroma initialization is not safe across concurrent jobs.
    for job in jobs:
        try:
            from app.orchestra.ai.ingestion.jobs import get_job_runner

            runner = get_job_runner()
            if runner.backend_name == "inprocess":
                from app.orchestra.ai.ingestion.orchestration import ingest_knowledge_item

                async with _local_ingestion:
                    await ingest_knowledge_item(job_id=str(job))
            else:
                runner.enqueue("ingest_knowledge_item", job_id=str(job))
        except Exception:
            log.warning("automation.ingestion_pending", extra={"job_id": str(job)})
