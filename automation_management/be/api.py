import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from pydantic import Field, ValidationError
from sqlalchemy import Float, func, select

from app.core.auth import current_user
from app.core.database import get_db
from app.core.rate_limit import client_ip, enforce_rate_limit
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.services.persistence.identity import get_identity
from app.yullo.services.spaces.hierarchy import lock_hierarchy

from .config import BIOS, PROFILES, Config, Draft, Preset, Settings, Strict
from .models import Bot, Run
from .profiles import logo, setup_profile
from .providers import SOURCES, description_source, discover, source_url
from .publisher import custom_config, dispatch, provision, provision_custom, publish
from .space_form import SpaceForm, read_form, save_form
from .worker import owned, queue

router = APIRouter(tags=["Bot panel"])


async def operator(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    settings = Settings()
    if not (settings.enabled and settings.owner_id and settings.operator_key):
        raise HTTPException(404, "Bot panel unavailable")
    expected = "Bearer " + settings.operator_key.get_secret_value()
    if not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), expected.encode()
    ):
        await enforce_rate_limit("bot_login", client_ip(request), 10, 300)
        raise HTTPException(401, "Invalid operator key")
    return settings.owner_id


async def panel_owner(request: Request, response: Response, db=Depends(get_db)):
    # Explicit credentials never fall through to a different signed-in account.
    if "authorization" in request.headers:
        return await operator(request, response)
    response.headers["Cache-Control"] = "private, no-store"
    if not Settings().enabled:
        raise HTTPException(404, "Bot panel unavailable")
    return (await current_user(request, db)).id


@router.get("/")
@router.get("/access")
async def access(owner=Depends(panel_owner)):
    return {"enabled": True, "account_id": owner}


class Create(Strict):
    kind: Preset
    handle: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,39}$")


class Revision(Strict):
    revision: int = Field(ge=1)


class Update(Revision):
    config: Config


class Approval(Revision):
    parent_revision: int = Field(ge=1)


class Edit(Revision):
    draft: Draft


def check(obj, version):
    if obj.revision != version:
        raise HTTPException(409, "This changed. Refresh and try again.")


async def target(bot_id: UUID, owner=Depends(panel_owner), db=Depends(get_db)):
    bot = await db.scalar(owned(owner).where(Bot.id == bot_id))
    if not bot:
        raise HTTPException(404, "Bot unavailable")
    return bot


async def lock(db, bot, data):
    await db.refresh(bot, with_for_update=True)
    check(bot, data.revision)


def catalogue(bot):
    if bot.kind == "custom":
        return {}
    return {
        **SOURCES[bot.kind],
        **{key: source_url(bot.kind, key) for key in bot.config["sources"]},
    }


def validate_sources(kind, sources):
    if kind == "custom":
        if sources != ["Space description"]:
            raise HTTPException(422, "Custom bots use the Space description.")
        return
    try:
        if len({source_url(kind, key) for key in sources}) == len(sources):
            return
    except ValueError:
        pass
    raise HTTPException(422, "Choose distinct, approved source pages.")


def describe(bot, space, parent):
    return dict(
        id=bot.id,
        kind=bot.kind,
        name=space.display_name,
        handle=space.slug,
        active=bot.active,
        revision=bot.revision,
        next_run=bot.next_run,
        config=bot.config,
        parent_revision=parent.context_version,
        live=space.status == "live",
        designed=bool(parent.appearance_config),
        sources=catalogue(bot),
    )


def root_spaces(owner):
    return (
        select(Space)
        .join(YulloSpace, YulloSpace.space_id == Space.id)
        .where(
            Space.owner_user_id == owner,
            Space.product == "yullo",
            Space.active.is_(True),
            Space.status != "archived",
            YulloSpace.parent_space_id.is_(None),
        )
    )


@router.post("/spaces/{space_id}/enable")
async def enable(space_id: UUID, owner=Depends(panel_owner), db=Depends(get_db)):
    await lock_hierarchy(db, owner)
    space = await db.scalar(root_spaces(owner).where(Space.id == space_id).with_for_update())
    if not space:
        raise HTTPException(404, "Space unavailable")
    # Bot.id is the Space primary key. Retrying must never reset a configured bot.
    existing = await db.get(Bot, space_id)
    if existing and existing.owner_id != owner:
        raise HTTPException(404, "Space unavailable")
    if existing is None:
        db.add(
            Bot(
                id=space_id, owner_id=owner, kind="custom",
                config=custom_config().model_dump(), active=False,
            )
        )
        await db.flush()
    return {"id": space_id, "created": existing is None}


@router.get("/bots")
async def bots(owner=Depends(panel_owner), db=Depends(get_db)):
    rows = await db.execute(
        owned(owner)
        .join(YulloSpace, YulloSpace.space_id == Bot.id)
        .add_columns(Space, YulloSpace)
        .order_by(Bot.kind, Space.slug)
    )
    # Listing an existing Space never enrolls it in automation.
    existing = await db.execute(
        root_spaces(owner)
        .with_only_columns(Space.id, Space.display_name.label("name"), Space.slug.label("handle"), Space.status)
        .where(~select(Bot.id).where(Bot.id == Space.id).exists())
        .order_by(Space.display_name, Space.id)
    )
    return {
        "spaces": [dict(row) for row in existing.mappings()],
        "profiles": {k: v[0] for k, v in PROFILES.items()},
        "templates": {
            kind: dict(
                kind=kind,
                display_name=name,
                handle=name.lower().replace(" ", "-"),
                description=BIOS[kind],
                category=kind.title(),
                presence="online",
                purpose="creator",
                logo_url=logo(kind),
                website="",
                explore_discovery=False,
                aura_instructions="Explain published posts using available Space evidence. "
                + instructions,
            )
            for kind, (name, instructions, _) in PROFILES.items()
        },
        "bots": [describe(*row) for row in rows],
    }


@router.post("/bots", status_code=201)
async def create(
    data: Create, background: BackgroundTasks, owner=Depends(panel_owner), db=Depends(get_db)
):
    await lock_hierarchy(db, owner)
    bot, jobs = await provision(db, owner, data.kind, data.handle)
    await db.commit()
    background.add_task(dispatch, jobs)
    return {"id": bot.id}


async def parse_form(payload: UploadFile) -> SpaceForm:
    # A 5 MB inline logo can exceed the multipart text field limit.
    raw = await payload.read(8_000_001)
    if len(raw) > 8_000_000:
        raise HTTPException(413, "Choose a smaller logo or shorten the notes.")
    try:
        return SpaceForm.model_validate_json(raw)
    except ValidationError as error:
        field = error.errors()[0]["loc"]
        label = str(field[0]).replace("_", " ") if field else "Space details"
        raise HTTPException(422, f"Check the {label} and try again.") from None


async def finish_form(db, bot, data, file, background, jobs):
    try:
        jobs.extend(await save_form(db, bot, data, file))
    except ValidationError:
        raise HTTPException(422, "Check the links and Space details.") from None
    await db.commit()
    background.add_task(dispatch, jobs)
    return {"id": bot.id}


@router.post("/bots/space", status_code=201)
async def create_space(
    background: BackgroundTasks,
    data: SpaceForm = Depends(parse_form),
    file: UploadFile | None = None,
    owner=Depends(panel_owner),
    db=Depends(get_db),
):
    if data.revision is not None or data.parent_revision is not None:
        raise HTTPException(422, "Use Edit Space for an existing bot.")
    if data.kind == "custom":
        bot, jobs = await provision_custom(db, owner, data)
    else:
        bot, jobs = await provision(db, owner, data.kind, data.handle)
    return await finish_form(db, bot, data, file, background, jobs)


@router.get("/bots/{bot_id}/space")
async def space_details(bot=Depends(target), db=Depends(get_db)):
    return await read_form(db, bot)


@router.patch("/bots/{bot_id}/space")
async def edit_space(
    background: BackgroundTasks,
    data: SpaceForm = Depends(parse_form),
    file: UploadFile | None = None,
    bot=Depends(target),
    db=Depends(get_db),
):
    await lock(db, bot, data)
    if data.kind != bot.kind or data.parent_revision is None:
        raise HTTPException(409, "Reopen the Space before editing.")
    await lock_hierarchy(db, bot.owner_id)
    bot.revision += 1
    return await finish_form(db, bot, data, file, background, [])


@router.post("/bots/{bot_id}/profile")
async def complete_profile(
    data: Approval, background: BackgroundTasks, bot=Depends(target), db=Depends(get_db)
):
    await lock(db, bot, data)
    if bot.kind == "custom":
        raise HTTPException(409, "Use Edit Space to update this profile.")
    if bot.kind == "travel":
        raise HTTPException(
            409, "The travel guide is already set up. Open Appearance to preview it."
        )
    jobs = await setup_profile(db, bot, data.parent_revision)
    bot.revision += 1
    await db.commit()
    background.add_task(dispatch, jobs)
    return {"id": bot.id}


class Booking(Approval):
    url: str = Field(min_length=10, max_length=500)


@router.post("/bots/{bot_id}/booking")
async def add_booking(data: Booking, bot=Depends(target), db=Depends(get_db)):
    from app.yullo.services.entities.contracts import EntityCommand
    from app.yullo.services.entities.service import create_owner_entity

    await lock(db, bot, data)
    parent = await db.get(YulloSpace, bot.id, with_for_update=True)
    if parent.context_version != data.parent_revision:
        raise HTTPException(409, "Profile changed. Refresh before adding a booking link.")
    link = await create_owner_entity(
        db,
        user_id=bot.owner_id,
        space_id=bot.id,
        command=EntityCommand(
            entity_type="action",
            identity_key="profile:booking",
            is_public=True,
            payload_json={
                "label": "Book a session",
                "kind": "booking",
                "destination_url": data.url,
                "relationship": "space_owner",
            },
        ),
    )
    bot.revision += 1
    return {"id": link.id}


@router.get("/bots/{bot_id}")
async def details(bot=Depends(target), db=Depends(get_db)):
    return describe(bot, await db.get(Space, bot.id), await db.get(YulloSpace, bot.id))


@router.patch("/bots/{bot_id}")
async def update(data: Update, bot=Depends(target), db=Depends(get_db)):
    await lock(db, bot, data)
    sources = data.config.sources
    validate_sources(bot.kind, sources)
    if data.config.interval_hours != bot.config["interval_hours"]:
        bot.next_run = datetime.now(UTC) + timedelta(hours=data.config.interval_hours)
    bot.config = data.config.model_dump()
    bot.revision += 1
    return {"revision": bot.revision}


@router.get("/bots/{bot_id}/sources")
async def sources(bot=Depends(target)):
    return {"available": catalogue(bot), "selected": bot.config["sources"]}


class AddSource(Revision):
    url: str = Field(max_length=256)


@router.post("/bots/{bot_id}/sources")
async def add_source(data: AddSource, bot=Depends(target), db=Depends(get_db)):
    await lock(db, bot, data)
    sources = [data.url, *bot.config["sources"]]
    if len(sources) > 15:
        raise HTTPException(422, "Choose up to 15 sources.")
    validate_sources(bot.kind, sources)
    bot.config = {**bot.config, "sources": sources}
    bot.revision += 1
    return {"revision": bot.revision}


@router.post("/bots/{bot_id}/sources/test")
async def probe(bot=Depends(target), db=Depends(get_db)):
    await enforce_rate_limit("managed_probe", str(bot.owner_id), 20, 3600)
    try:
        async with asyncio.timeout(30):
            if bot.kind == "custom":
                found = description_source(await get_identity(db, bot.id, bot.owner_id), set())
            else:
                found = await discover(bot.kind, bot.config["sources"], set())
    except Exception:
        raise HTTPException(502, "Source unavailable.") from None
    if not found:
        raise HTTPException(404, "No usable material found.")
    return found[0]


@router.post("/bots/{bot_id}/run", status_code=202)
async def run_once(data: Revision, bot=Depends(target), db=Depends(get_db)):
    await enforce_rate_limit("managed_run", str(bot.id), 12, 3600)
    await lock(db, bot, data)
    await queue(db, bot, datetime.now(UTC), manual=True)
    return {"state": "queued"}


@router.post("/bots/{bot_id}/pause")
async def pause(data: Revision, bot=Depends(target), db=Depends(get_db)):
    await lock(db, bot, data)
    bot.active = False
    bot.revision += 1
    for run in await db.scalars(
        select(Run)
        .where(Run.bot_id == bot.id, Run.state.in_(("running", "queued")))
        .with_for_update()
    ):
        run.state, run.message, run.finished = "skipped", "Paused", datetime.now(UTC)
    return {"revision": bot.revision}


@router.post("/bots/{bot_id}/resume")
async def resume(data: Revision, bot=Depends(target), db=Depends(get_db)):
    await lock(db, bot, data)
    if bot.kind == "custom" and not description_source(
        await get_identity(db, bot.id, bot.owner_id), set()
    ):
        raise HTTPException(422, "Add a Space description before starting the schedule.")
    bot.active = True
    bot.revision += 1
    return {"revision": bot.revision}


@router.get("/bots/{bot_id}/runs")
@router.get("/bots/{bot_id}/content")
async def history(bot=Depends(target), db=Depends(get_db)):
    rows = await db.execute(
        select(Run, Space.slug)
        .outerjoin(
            Space,
            (Space.id == Run.post_id)
            & (Space.owner_user_id == bot.owner_id)
            & (Space.product == "yullo")
            & (Space.status == "live")
            & Space.active.is_(True),
        )
        .where(Run.bot_id == bot.id)
        .order_by((Run.state == "review").desc(), Run.created.desc())
        .limit(100)
    )
    return [
        dict(
            id=r.id,
            state=r.state,
            created=r.created,
            finished=r.finished,
            message=r.message,
            evidence=r.evidence,
            draft=r.draft,
            tokens=r.tokens,
            model=r.model,
            revision=r.revision,
            post_id=r.post_id,
            post_handle=slug,
        )
        for r, slug in rows
    ]


@router.get("/usage")
async def usage(owner=Depends(panel_owner), db=Depends(get_db)):
    rows = await db.execute(
        select(
            Run.bot_id,
            func.sum(Run.tokens),
            func.count(Run.tokens),
            func.sum(Run.evidence["estimated_usd"].astext.cast(Float)),
        )
        .where(Run.bot_id.in_(owned(owner).with_only_columns(Bot.id)))
        .group_by(Run.bot_id)
    )
    return {
        str(bot): {"tokens": tokens, "measured": count, "known_estimated_usd": cost}
        for bot, tokens, count, cost in rows
    }


async def review(db, owner, run_id, data):
    bot = await db.scalar(
        owned(owner).join(Run, Run.bot_id == Bot.id).where(Run.id == run_id).with_for_update(of=Bot)
    )
    if not bot:
        raise HTTPException(404, "Draft unavailable")
    run = await db.get(Run, run_id, with_for_update=True)
    check(run, data.revision)
    if run.state != "review":
        raise HTTPException(409, "Already reviewed.")
    run.revision += 1
    return bot, run


@router.patch("/content/{run_id}")
async def edit(run_id: UUID, data: Edit, owner=Depends(panel_owner), db=Depends(get_db)):
    _, run = await review(db, owner, run_id, data)
    run.draft = data.draft.model_dump()
    return {"revision": run.revision}


@router.post("/content/{run_id}/reject")
async def reject(run_id: UUID, data: Revision, owner=Depends(panel_owner), db=Depends(get_db)):
    _, run = await review(db, owner, run_id, data)
    run.state = "rejected"
    return {"state": run.state}


@router.post("/content/{run_id}/approve")
async def approve(
    run_id: UUID,
    data: Approval,
    background: BackgroundTasks,
    owner=Depends(panel_owner),
    db=Depends(get_db),
):
    await enforce_rate_limit("managed_publish", str(owner), 20, 3600)
    bot, run = await review(db, owner, run_id, data)
    if not bot.active:
        raise HTTPException(409, "Resume before publishing.")
    jobs = await publish(db, bot, run, data.parent_revision)
    background.add_task(dispatch, jobs)
    return {"post_id": run.post_id}
