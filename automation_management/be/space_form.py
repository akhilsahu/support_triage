"""Operator Space form. Only the caller resolves the authenticated bot."""
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from fastapi import HTTPException, UploadFile
from pydantic import Field, StrictBool
from sqlalchemy import select

from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.orchestra.ai.ingestion.storage import put
from app.yullo.schemas.forms.identity import (
    HandleChangeRequest,
    IdentityFormUpdate,
    PresenceType,
    SpacePurpose,
)
from app.yullo.services.persistence.identity import change_handle, get_identity, update_identity
from app.yullo.services.sources.contracts import FileSourceInput, TextSourceInput, UrlSourceInput
from app.yullo.services.sources.service import SourceService

from .config import Kind, Strict


class SpaceForm(Strict):
    kind: Kind
    revision: int | None = Field(None, ge=1)
    parent_revision: int | None = Field(None, ge=1)
    handle: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,39}$")
    display_name: str = Field(min_length=1, max_length=200)
    purpose: SpacePurpose
    presence: PresenceType
    description: str = Field(max_length=280)
    category: str = Field(max_length=100)
    website: str = Field(max_length=500)
    logo_url: str | None = Field(None, max_length=7_000_000)
    aura_instructions: str = Field(max_length=1000)
    explore_discovery: StrictBool
    links: list[str] = Field(default_factory=list, max_length=10)
    notes: str = Field("", max_length=50000)
    public_resource: StrictBool = False
    ingest: StrictBool = True


async def read_form(db, bot):
    identity = await get_identity(db, bot.id, bot.owner_id)
    sources = await SourceService().get_space_sources(db, bot.id)
    return {
        "kind": bot.kind,
        "handle": identity.slug,
        "revision": bot.revision,
        "parent_revision": identity.revision,
        "display_name": identity.display_name,
        "purpose": identity.purpose,
        "presence": identity.presence or "online",
        "category": identity.category or "",
        "description": identity.description or "",
        "logo_url": identity.logo_url or "",
        "website": identity.website or "",
        "aura_instructions": identity.aura_instructions,
        "explore_discovery": identity.explore_discovery,
        "saved": [{"title": s.title or s.source_type, "status": s.status} for s in sources],
    }


MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


async def save_form(db, bot, data: SpaceForm, file: UploadFile | None):
    await db.get(Space, bot.id, with_for_update=True)
    await db.get(YulloSpace, bot.id, with_for_update=True)
    identity = await get_identity(db, bot.id, bot.owner_id)
    if data.parent_revision is not None and data.parent_revision != identity.revision:
        raise HTTPException(409, "Space changed. Reopen the form before saving.")
    if data.handle != identity.slug:
        if await db.scalar(select(Space.id).where(Space.slug == data.handle)):
            raise HTTPException(409, "Handle unavailable. Choose another handle.")
        identity = await change_handle(
            db,
            bot.id,
            bot.owner_id,
            HandleChangeRequest(handle=data.handle, expected_revision=identity.revision),
        )
    changes = {}
    for key in (
        "display_name",
        "purpose",
        "presence",
        "description",
        "category",
        "website",
        "logo_url",
        "aura_instructions",
        "explore_discovery",
    ):
        value = getattr(data, key)
        previous = getattr(identity, key)
        if value is not None and value != (previous if previous is not None else ""):
            changes[key] = value
    if changes:
        for key in ("category", "description"):
            if key in changes:
                changes[key + "_source"] = "owner"
        await update_identity(
            db,
            bot.id,
            bot.owner_id,
            IdentityFormUpdate(
                expected_revision=identity.revision, generate_missing_category=False, **changes
            ),
        )

    options = dict(ingest=data.ingest, public_resource=data.public_resource)
    commands = {}
    for link in data.links:
        if len(link) > 2048:
            raise HTTPException(422, "Use a shorter link.")
        command = UrlSourceInput(url=link, **options)
        commands[uuid5(NAMESPACE_URL, command.url)] = command
    if data.notes:
        commands[uuid5(bot.id, "notes:" + data.notes)] = TextSourceInput(
            title="Space notes", text=data.notes, **options
        )
    if file:
        name = Path((file.filename or "").replace("\\", "/")).name[:200]
        ext = Path(name).suffix.lower()
        if ext not in MIME:
            raise HTTPException(422, "Choose a document or image in a supported format.")
        limit = (20 if MIME[ext].startswith("image/") else 30) * 1024**2
        body = await file.read(limit + 1)
        if not body or len(body) > limit:
            raise HTTPException(
                422, "Use a nonempty file up to 20 MB for images or 30 MB for documents."
            )
        token = uuid5(bot.id, sha256(body).hexdigest() + ext)
        blob = await put(
            space_id=bot.id, key=f"file_{token.hex}{ext}", body=body, content_type=MIME[ext]
        )
        commands[token] = FileSourceInput(title=name, blob_key=blob, mime_type=MIME[ext], **options)
    jobs = []
    service = SourceService()
    for key, command in commands.items():
        accepted = await service.accept_source(
            db, user_id=bot.owner_id, space_id=bot.id, command=command, idempotency_key=key
        )
        if data.ingest:
            jobs.append(accepted.job_id)
    return jobs
