import logging
import uuid
import re
from typing import Literal
from datetime import datetime, timedelta
from sse_starlette.sse import EventSourceResponse
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Response, UploadFile, Request, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from app.core.database import get_db
from app.core.auth import current_user
from app.models.user import User
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.models.yullo_config import YulloConfig
from app.models.knowledge_base import KnowledgeBaseItem
from app.models.ingestion_job import IngestionJob
from app.schemas.yullo_onboarding import (
    DraftSpaceResponse,
    OnboardingDraftCreate,
    OnboardingDraftUpdate,
    HandleValidateRequest,
    HandleValidateResponse,
    SourceUrlRequest,
    SourceTextRequest,
    SourceUpdateRequest,
    SourceDeleteRequest,
    PreviewRequest,
    LaunchRequest,
    SpaceSourceResponse,
    GenerateSummaryRequest,
    GenerateSummaryResponse
)
from app.yullo.services.sources.service import SourceService
from app.yullo.schemas.inference import DraftQuestion
from app.yullo.services.sources.contracts import FileSourceInput, UrlSourceInput, TextSourceInput
from app.yullo.services.spaces.creation import create_or_resolve_yullo_space
from app.yullo.services.spaces.publication import publish_space
from app.yullo.services.spaces.hierarchy import lock_hierarchy, mark_managed, require_no_children
from app.yullo.services.spaces.handles import reserve_wizard_link, validate_handle_format_and_availability
from app.orchestra.ai.data_generation.identity_generate import suggest_about

router = APIRouter(prefix="/yullo/onboarding", tags=["yullo-onboarding"])


def _active_draft(user_id: uuid.UUID):
    # Older accounts may have multiple unfinished drafts. Keep all wizard routes consistent.
    return select(Space).where(
        Space.owner_user_id == user_id, Space.product == "yullo",
        Space.status == "draft", Space.current_step != "managed",
    ).order_by(Space.created_at.desc(), Space.id.desc()).limit(1)


async def _resolve_source_space(db: AsyncSession, *, user_id: uuid.UUID, space_id: uuid.UUID | None) -> Space:
    query = select(Space).where(Space.owner_user_id == user_id, Space.product == "yullo")
    if space_id is None:
        await lock_hierarchy(db, user_id)
        query = _active_draft(user_id)
    else:
        query = query.where(Space.id == space_id)
    space = (await db.execute(query)).scalars().first()
    if not space:
        raise HTTPException(status_code=404, detail="Yullo space not found or not owned by user")
    return space


def _enqueue_ingestion(job_id: uuid.UUID) -> None:
    from app.orchestra.ai.ingestion.jobs import get_job_runner

    get_job_runner().enqueue("ingest_knowledge_item", job_id=str(job_id))

@router.get("/draft", response_model=DraftSpaceResponse)
async def get_draft(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(_active_draft(user.id))
    draft = result.scalars().first()
    if not draft:
        raise HTTPException(status_code=404, detail="No active draft found.")
        
    source_service = SourceService()
    sources = await source_service.get_space_sources(db, draft.id)
    return await _build_draft_response(db, draft, sources)

@router.delete("/draft", response_model=DraftSpaceResponse)
async def reset_draft(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """Older clients request a fresh wizard here. Preserve the previous private
    Space and its sources. Intentional deletion uses the Space-specific route.
    """
    await lock_hierarchy(db, user.id)
    result = await db.execute(_active_draft(user.id))
    existing = result.scalars().first()
    if existing:
        await require_no_children(db, existing.id)
        await mark_managed(db, existing.id)

    temp_slug = f"draft-{uuid.uuid4().hex}"
    created = await create_or_resolve_yullo_space(
        db,
        owner_user_id=user.id,
        slug=temp_slug,
        purpose="business",
        title="My Space",
        status="draft",
        current_step="claim"
    )
    await db.commit()
    
    refreshed = await db.execute(
        select(Space).where(Space.id == created.space.id)
    )
    return await _build_draft_response(db, refreshed.scalars().first(), [])

async def _build_draft_response(db: AsyncSession, draft: Space, sources=None):
    if sources is None:
        sources = []
            
    config = await db.scalar(select(YulloConfig).where(YulloConfig.space_id == draft.id))
    return {
        "id": draft.id,
        "purpose": draft.purpose,
        "name": draft.display_name,
        "handle": draft.slug,
        "image_url": draft.logo_url,
        "current_step": draft.current_step,
        "status": draft.status,
        # Keep the owner projection intact, including sharing state and revisions.
        "sources": sources,
        "profile_inputs": (config.settings or {}).get("onboarding_inputs") if config else None,
    }

@router.post("/draft", response_model=DraftSpaceResponse)
async def create_draft(req: OnboardingDraftCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await lock_hierarchy(db, user.id)
    # Idempotency: check if one already exists
    result = await db.execute(_active_draft(user.id))
    existing = result.scalars().first()
    if req.keep_draft_id is not None:
        if not existing or existing.id != req.keep_draft_id:
            raise HTTPException(409, "Your draft changed. Refresh before starting another profile.")
        # Keep the original private and editable by ID. Create the next draft
        # under the same owner lock and transaction so failure leaves it unchanged.
        await mark_managed(db, existing.id)
    elif existing:
        # Opening the wizard twice must not reset an existing draft's purpose.
        sources = await SourceService().get_space_sources(db, existing.id)
        return await _build_draft_response(db, existing, sources)
        
    temp_slug = f"draft-{uuid.uuid4().hex}"
    created = await create_or_resolve_yullo_space(
        db,
        owner_user_id=user.id,
        slug=temp_slug,
        purpose=req.purpose,
        title="My Space",
        status="draft",
        current_step="claim"
    )
    await db.commit()
    
    # Refresh newly created draft Space for relationships
    refreshed = await db.execute(
        select(Space).where(Space.id == created.space.id)
    )
    return await _build_draft_response(db, refreshed.scalars().first(), [])

@router.patch("/draft", response_model=DraftSpaceResponse)
async def update_draft(req: OnboardingDraftUpdate, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await lock_hierarchy(db, user.id)
    result = await db.execute(_active_draft(user.id).with_for_update())
    draft = result.scalars().first()
    if not draft or (req.space_id is not None and draft.id != req.space_id):
        raise HTTPException(status_code=404, detail="No active draft found.")
        
    if req.name is not None:
        trimmed_name = req.name.strip()
        if trimmed_name:
            draft.display_name = trimmed_name

    if req.purpose is not None:
        from app.yullo.services.persistence.identity import normalize_purpose
        canonical_p = normalize_purpose(req.purpose)
        draft.purpose = canonical_p
        
        yullo_space = await db.scalar(select(YulloSpace).where(YulloSpace.space_id == draft.id))
        if yullo_space:
            yullo_space.purpose = canonical_p

    if req.profile_inputs is not None or any(value is not None for value in (req.description, req.description_source, req.category, req.category_source)):
        yullo_config = await db.scalar(select(YulloConfig).where(YulloConfig.space_id == draft.id))
        if not yullo_config:
            yullo_config = YulloConfig(space_id=draft.id, settings={})
            db.add(yullo_config)
            
        settings = dict(yullo_config.settings) if yullo_config.settings else {}
        identity_settings = dict(settings.get("identity", {}))
        if req.description is not None:
            identity_settings["description"] = req.description
        if req.description_source is not None:
            identity_settings["description_source"] = req.description_source
        if req.category is not None:
            identity_settings["category"] = req.category
        if req.category_source is not None:
            identity_settings["category_source"] = req.category_source
        settings["identity"] = identity_settings
        if req.profile_inputs is not None:
            if req.space_id and req.name and req.name.strip() and req.name.strip() != "My Space":
                if await reserve_wizard_link(db, draft, user.id, req.profile_inputs.handle,
                                             settings.get("wizard_reserved_link")):
                    settings["wizard_reserved_link"] = draft.slug
            # Keep incomplete form text out of canonical identity/website entities.
            # Publication still validates through the existing identity and handle services.
            settings["onboarding_inputs"] = req.profile_inputs.model_dump(mode="json")
        yullo_config.settings = settings
    
    await db.commit()
    
    source_service = SourceService()
    sources = await source_service.get_space_sources(db, draft.id)
    return await _build_draft_response(db, draft, sources)

@router.post("/validate-handle", response_model=HandleValidateResponse)
async def validate_handle(req: HandleValidateRequest, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await validate_handle_format_and_availability(db, req.handle, user.id)

@router.post("/reserve-handle")
async def reserve_handle(req: HandleValidateRequest, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await lock_hierarchy(db, user.id)
    clean_handle = req.handle.strip().lower()
    
    result = await db.execute(_active_draft(user.id))
    draft = result.scalars().first()
    if not draft or (req.space_id is not None and req.space_id != draft.id):
        raise HTTPException(status_code=404, detail="No active draft found.")

    validation = await validate_handle_format_and_availability(db, clean_handle, user.id)
    if not validation["valid"]:
        raise HTTPException(status_code=400, detail=validation["reason"])

    if draft.slug == clean_handle:
        draft.handle_reserved_until = datetime.utcnow() + timedelta(hours=72)
        draft.current_step = "teach"
        await db.commit()
        return {"ok": True}
        
    collision = await db.execute(select(Space).where(Space.slug == clean_handle).with_for_update())
    other_space = collision.scalars().first()
    if other_space:
        if other_space.product != "yullo" or other_space.status != "draft" or other_space.current_step == "managed":
            raise HTTPException(status_code=400, detail="Handle is taken.")
        if other_space.handle_reserved_until and other_space.handle_reserved_until > datetime.utcnow():
            raise HTTPException(status_code=400, detail="Handle is taken.")
            
        other_space.slug = f"expired-{uuid.uuid4().hex[:8]}"
        await db.flush()
        
    try:
        draft.slug = clean_handle
        draft.handle_reserved_until = datetime.utcnow() + timedelta(hours=72)
        draft.current_step = "teach"
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Failed to reserve handle. It may have been taken.")
        
    return {"ok": True}

@router.post("/sources/url", response_model=SpaceSourceResponse)
async def add_source_url(
    req: SourceUrlRequest, 
    background_tasks: BackgroundTasks,
    user: User = Depends(current_user), 
    db: AsyncSession = Depends(get_db)
):
    draft = await _resolve_source_space(db, user_id=user.id, space_id=req.space_id)
        
    target_url = req.url.strip()
    if not target_url.lower().startswith(("http://", "https://")):
        target_url = f"https://{target_url}"

    command = UrlSourceInput(url=target_url, title=req.title, ingest=req.ingest, public_resource=req.public_resource)
    service = SourceService()
    try:
        accepted = await service.accept_source(
            db=db,
            user_id=user.id,
            space_id=draft.id,
            command=command,
            idempotency_key=uuid.uuid5(uuid.NAMESPACE_URL, target_url)
        )
        if not req.ingest:
            await db.commit()
            return await service.get_source(db, user_id=user.id, source_id=accepted.item_id)

        # This worker owns indexing and extraction; the dispatcher must not
        # duplicate it. Repeated submissions return the existing job state.
        preview_job = await db.get(IngestionJob, accepted.job_id)
        preview_item = await db.get(KnowledgeBaseItem, accepted.item_id)
        if preview_job and preview_job.status in ('running', 'done', 'failed', 'cancelled'):
            await db.commit()
            return await service.get_source(db, user_id=user.id, source_id=accepted.item_id)
        if preview_job:
            preview_job.status = 'running'
            preview_job.stage_detail = 'Reading source...'
            preview_job.progress = 25
        if preview_item:
            preview_item.ingestion_status = 'processing'
            preview_item.source_metadata = {**(preview_item.source_metadata or {}),
                                            'status': 'processing', 'stage': 'Reading source...', 'progress': 25}
        await db.commit()

        if req.background:
            # Mark job and item as processing in the background immediately
            preview_job = await db.get(IngestionJob, accepted.job_id)
            if preview_job and preview_job.status in ('pending_confirm', 'awaiting_confirmation'):
                preview_job.status = "running"
                preview_job.stage_detail = "Generating preview..."
                preview_job.progress = 25
            kb_item = await db.get(KnowledgeBaseItem, accepted.item_id)
            if kb_item:
                meta = kb_item.source_metadata or {}
                meta.update({"status": "processing", "stage": "Generating preview...", "progress": 25})
                kb_item.source_metadata = meta
            await db.commit()

            async def _bg_preview_task(
                space_id: uuid.UUID,
                user_id: uuid.UUID,
                item_id: uuid.UUID,
                job_id: uuid.UUID,
                url: str
            ):
                from app.core.database import AsyncSessionLocal
                from app.yullo.services.sources.preview import extract_and_persist_link_preview
                async with AsyncSessionLocal() as session:
                    try:
                        await extract_and_persist_link_preview(
                            db=session,
                            user_id=user_id,
                            space_id=space_id,
                            item_id=item_id,
                            url=url,
                        )
                    except Exception as bg_err:
                        logger.error(f"Background preview failed for {url}: {bg_err}", exc_info=True)
                        await session.rollback()
                        item = await session.scalar(select(KnowledgeBaseItem).where(
                            KnowledgeBaseItem.id == item_id,
                            KnowledgeBaseItem.space_id == space_id,
                        ).with_for_update().execution_options(populate_existing=True))
                        if not item:
                            return
                        job = await session.get(IngestionJob, job_id)
                        if not job or (job.source_version or 1) != (item.source_version or 1):
                            return
                        if job and job.status == 'running':
                            job.status = 'failed'
                            job.stage_detail = 'Preview failed'
                        meta = dict(item.source_metadata or {})
                        meta.update({'status': 'failed', 'error_msg': 'Website preview failed'})
                        item.source_metadata = meta
                        await session.commit()

            background_tasks.add_task(
                _bg_preview_task,
                draft.id,
                user.id,
                accepted.item_id,
                accepted.job_id,
                target_url
            )

            return {
                "id": accepted.item_id,
                "source_type": "url",
                "content_ref": target_url,
                "status": "processing",
                "title": req.title or target_url,
                "facts": [],
                "target_badges": ["About", "Category", "Aura knowledge"],
                "preview_excerpt": "",
                "is_confirmed": True,
                "prompt_version": "v1",
                "source_version": 1,
                "error_msg": None,
                "created_at": datetime.utcnow(),
                "stage": "Generating preview...",
                "progress": 25,
            }

        from app.yullo.services.sources.preview import extract_and_persist_link_preview
        preview_res = await extract_and_persist_link_preview(
            db=db,
            user_id=user.id,
            space_id=draft.id,
            item_id=accepted.item_id,
            url=target_url
        )

        return {
            "id": accepted.item_id,
            "source_type": "url",
            "content_ref": target_url,
            "status": preview_res.get("status", "ready"),
            "title": preview_res.get("title", target_url),
            "facts": preview_res.get("facts", []),
            "target_badges": preview_res.get("target_badges", ["About", "Category", "Aura knowledge"]),
            "preview_excerpt": preview_res.get("raw_text", ""),
            "is_confirmed": preview_res.get("is_confirmed", True),
            "prompt_version": preview_res.get("prompt_version", "v1"),
            "source_version": preview_res.get("source_version", 1),
            "error_msg": None,
            "created_at": datetime.utcnow(),
            "favicon_url": preview_res.get("favicon_url"),
            "preview_image_url": preview_res.get("preview_image_url"),
            "assets": preview_res.get("assets"),
        }
    except Exception as e:
        await db.rollback()
        raise e

@router.post("/sources/text", response_model=SpaceSourceResponse)
async def add_source_text(req: SourceTextRequest, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    draft = await _resolve_source_space(db, user_id=user.id, space_id=req.space_id)
        
    command = TextSourceInput(title=req.title or "Pasted Text", text=req.text, ingest=req.ingest, public_resource=req.public_resource)
    service = SourceService()
    try:
        # Use a stable hash of the text for idempotency
        import hashlib
        text_hash = hashlib.md5(req.text.encode('utf-8')).hexdigest()
        accepted = await service.accept_source(
            db=db,
            user_id=user.id,
            space_id=draft.id,
            command=command,
            idempotency_key=uuid.UUID(text_hash.ljust(32, '0')[:32])
        )
        await db.commit()
        if req.ingest:
            _enqueue_ingestion(accepted.job_id)
        return await service.get_source(db, user_id=user.id, source_id=accepted.item_id)
    except Exception as e:
        await db.rollback()
        raise e


@router.post("/sources/file", response_model=SpaceSourceResponse)
async def add_source_file(
    file: UploadFile = File(...),
    space_id: uuid.UUID | None = Form(None),
    ingest: bool = Form(True),
    public_resource: bool = Form(False),
    image_mode: Literal['text', 'visual'] = Form('text'),
    image_context: str = Form('', max_length=10000),
    image_caption: str = Form('', max_length=2000),
    collection_id: uuid.UUID | None = Form(None),
    collection_title: str = Form('', max_length=200),
    image_order: int = Form(0, ge=0, le=9),
    upload_id: uuid.UUID | None = Form(None),
    replaces: uuid.UUID | None = Form(None),
    expected_version: int | None = Form(None),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    space = await _resolve_source_space(db, user_id=user.id, space_id=space_id)
    original_filename = (file.filename or "document").replace("\\", "/").split("/")[-1].strip()
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", original_filename)[:200] or "document"
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    allowed_extensions = {"pdf", "docx", "txt", "md", "markdown", "textclipping", "png", "jpg", "jpeg", "webp"}
    if extension not in allowed_extensions:
        raise HTTPException(status_code=400, detail="Use a PDF, DOCX, TXT, Markdown, text clipping, PNG, JPG or WebP file")

    limit_mb = 20 if extension in {"png", "jpg", "jpeg", "webp"} else 30
    max_bytes = limit_mb * 1024 * 1024
    body = await file.read(max_bytes + 1)
    if not body:
        raise HTTPException(status_code=400, detail="The uploaded file is empty")
    if len(body) > max_bytes:
        raise HTTPException(status_code=400, detail=f"File is larger than {limit_mb} MB")

    mime_type = file.content_type or "application/octet-stream"
    if extension == "textclipping":
        from app.yullo.services.sources.clipping import clipping_text

        try:
            body = clipping_text(body).encode("utf-8")
        except ValueError:
            raise HTTPException(400, "This clipping has no readable text. Paste the selection instead.")
        filename = filename.rsplit(".", 1)[0] + ".txt"
        mime_type = "text/plain"

    if image_mode == 'visual':
        from app.orchestra.ai.embedding.multimodal import visual_available
        if extension not in {'png', 'jpg', 'jpeg', 'webp'}:
            raise HTTPException(422, 'Visual mode requires a PNG, JPG or WebP image')
        if ingest and not visual_available():
            raise HTTPException(503, 'Visual image search is not configured yet')

    from app.orchestra.ai.ingestion.storage import put as storage_put

    import hashlib
    digest = hashlib.sha256(body).hexdigest()
    effective_upload_id = upload_id or uuid.uuid4()

    blob_key = await storage_put(
        space_id=space.id,
        key=f"file_{effective_upload_id.hex}{digest[:16]}_{filename}",
        body=body,
        content_type=mime_type,
    )
    service = SourceService()
    accepted = await service.accept_source(
        db=db,
        user_id=user.id,
        space_id=space.id,
        command=FileSourceInput(
            title=filename,
            blob_key=blob_key,
            mime_type=mime_type,
            ingest=ingest, public_resource=public_resource,
            image_mode=image_mode, image_context=image_context, image_caption=image_caption,
            collection_id=collection_id, collection_title=collection_title, image_order=image_order,
        ),
        idempotency_key=effective_upload_id,
    )
    if replaces:
        previous = await db.scalar(select(KnowledgeBaseItem).where(
            KnowledgeBaseItem.id == replaces, KnowledgeBaseItem.space_id == space.id,
            KnowledgeBaseItem.item_type == "document").with_for_update())
        if not previous or expected_version != (previous.source_version or 1) or previous.id == accepted.item_id:
            raise HTTPException(409, "The original file changed. Refresh and try again.")
        from app.models.kb_fact import KBFact
        excluded = (await db.execute(select(KBFact.subject, KBFact.label, KBFact.value).where(
            KBFact.source_item_id == previous.id, KBFact.superseded_by_id.is_(None),
            (KBFact.review_status == "rejected") | ((KBFact.maintenance_mode == "owner_override") & ~KBFact.verified),
        ))).all()
        from app.yullo.services.persistence.appearance import capture_source_cards
        current = await db.get(KnowledgeBaseItem, accepted.item_id)
        current.source_metadata = {**(current.source_metadata or {}),
                                   "replacement_cards": await capture_source_cards(db, previous),
                                   "file_edition": (previous.source_metadata or {}).get("file_edition", 1) + 1,
                                   "excluded_fact_keys":
                                   list((previous.source_metadata or {}).get("excluded_fact_keys", [])) + [list(k) for k in excluded]}
        linked = (previous.source_metadata or {}).get("appearance_cover_id")
        if linked:
            from app.yullo.services.persistence.appearance_images import use_source_cover
            await use_source_cover(db, user_id=user.id, space_id=space.id, source=current, replacing_asset=linked)
        await service.delete_source(db, user_id=user.id, space_id=space.id, source_id=replaces,
                                    expected_source_version=expected_version)
    await db.commit()
    if ingest:
        _enqueue_ingestion(accepted.job_id)
    return await service.get_source(db, user_id=user.id, source_id=accepted.item_id)


@router.get("/spaces/{space_id}/sources", response_model=list[SpaceSourceResponse])
async def list_space_sources(
    space_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await _resolve_source_space(db, user_id=user.id, space_id=space_id)
    return await SourceService().get_space_sources(db, space_id)


@router.get("/spaces/{space_id}/sources/stream")
async def stream_space_sources(
    space_id: uuid.UUID,
    request: Request,
    user: User = Depends(current_user),
):
    from app.yullo.services.sources.stream import source_stream

    async def fetch_latest_sources():
        async for db in get_db():
            await _resolve_source_space(db, user_id=user.id, space_id=space_id)
            sources = await SourceService().get_space_sources(db, space_id)
            return [s.model_dump(mode="json") for s in sources]
        return []

    async def event_generator():
        async for event in source_stream.subscribe(space_id, fetch_latest_sources):
            if await request.is_disconnected():
                break
            yield event

    return EventSourceResponse(event_generator())


@router.get("/sources/{source_id}", response_model=SpaceSourceResponse)
async def get_source(
    source_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await SourceService().get_source(db, user_id=user.id, source_id=source_id)


@router.get('/source-capabilities')
async def source_capabilities(user: User = Depends(current_user)):
    from app.orchestra.ai.embedding.multimodal import visual_available
    return {'visual_images': visual_available(), 'max_images': 10, 'max_image_bytes': 20 * 1024 * 1024}


@router.get('/sources/{source_id}/image')
async def owner_source_image(source_id: uuid.UUID, user: User = Depends(current_user),
                             db: AsyncSession = Depends(get_db)):
    from fastapi.responses import Response
    from app.models.knowledge_base import KnowledgeBaseItem
    from app.yullo.services.sources.visual import image_bytes
    await SourceService().get_source(db, user_id=user.id, source_id=source_id)
    source = await db.get(KnowledgeBaseItem, source_id)
    return Response(await image_bytes(source, original_fallback=True), media_type='image/webp',
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


@router.get("/sources/{source_id}/content")
async def get_source_content(
    source_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    service = SourceService()
    await service.get_source(db, user_id=user.id, source_id=source_id)
    item = await db.get(KnowledgeBaseItem, source_id)
    metadata = item.source_metadata or {}
    blob_key = metadata.get("extracted_text_blob_key")
    if blob_key:
        from app.orchestra.ai.ingestion.storage import materialize

        async with materialize(blob_key) as path:
            content = path.read_text(encoding="utf-8", errors="replace")
    else:
        content = metadata.get("raw_text") or metadata.get("preview_excerpt") or ""
    return Response(content=content, media_type="text/plain; charset=utf-8")


@router.patch("/sources/{source_id}", response_model=SpaceSourceResponse)
async def update_source(
    source_id: uuid.UUID,
    req: SourceUpdateRequest,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    service = SourceService()
    job_id = None
    if req.is_confirmed is not None:
        job_id = await service.set_source_confirmation(
            db,
            user_id=user.id,
            source_id=source_id,
            is_confirmed=req.is_confirmed,
        )
    await db.commit()
    if job_id:
        _enqueue_ingestion(job_id)
    return await service.get_source(db, user_id=user.id, source_id=source_id)

@router.get("/sources/{source_id}/deletion-impact")
async def get_source_deletion_impact(
    source_id: uuid.UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await SourceService().get_deletion_impact(db, user_id=user.id, source_id=source_id)


@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: uuid.UUID,
    req: SourceDeleteRequest | None = Body(default=None),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    service = SourceService()
    payload = req or SourceDeleteRequest()
    return await service.delete_source(
        db,
        user_id=user.id,
        space_id=None,
        source_id=source_id,
        derived_data=payload.derived_data,
        expected_source_version=payload.expected_source_version,
    )

@router.post("/draft/{space_id}/ask")
async def ask_draft(space_id: uuid.UUID, body: DraftQuestion, response: Response,
                    user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    from app.core.rate_limit import enforce_rate_limit
    from app.orchestra.ai.db_utils.source_loader import resolve_space_kb_ids
    from app.yullo.api.public import build_aura_preparation
    from app.yullo.config.inference import get_chat_model_config
    from app.yullo.schemas.retrieval import YulloExecutionContext
    from app.yullo.services.conversations.preview import preview_answer

    response.headers["Cache-Control"] = "no-store"
    space = await _resolve_source_space(db, user_id=user.id, space_id=space_id)
    if not space.active or space.status != "draft" or space.current_step == "managed":
        raise HTTPException(404, "Draft unavailable")
    from app.yullo.services.conversations.limits import reserve_question
    await enforce_rate_limit("yullo_draft_preview", str(user.id), limit=5, window_sec=60)
    await reserve_question("aura")
    context = YulloExecutionContext(
        space_id=space.id, is_preview=True,
        kb_ids=await resolve_space_kb_ids(db, space.id, product="yullo"),
    )
    from types import SimpleNamespace
    history = []
    for turn in body.exchanges:
        history.append(SimpleNamespace(role="user", message=turn.question))
        if turn.answer:
            history.append(SimpleNamespace(role="assistant", message=turn.answer))
    if not history:
        history = [SimpleNamespace(role="user", message=q) for q in body.previous_questions]
    return await preview_answer(body.question, context=context, history_entries=history,
                                prepare=build_aura_preparation(db, get_chat_model_config()))


@router.post("/preview")
async def generate_preview(req: PreviewRequest, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await lock_hierarchy(db, user.id)
    result = await db.execute(_active_draft(user.id))
    draft = result.scalars().first()
    if not draft:
        raise HTTPException(status_code=404, detail="No active draft found.")
        
    draft.current_step = "preview"
    draft.preview_context_version = draft.context_version
    await db.commit()
    
    return {"ok": True, "message": "Preview generated successfully."}

@router.post("/launch")
async def launch_space(
    req: LaunchRequest | None = Body(default=None),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    await lock_hierarchy(db, user.id)
    selected_id = req.space_id if req else None
    query = select(Space).where(Space.owner_user_id == user.id, Space.product == "yullo")
    if selected_id:
        query = query.where(Space.id == selected_id)
    else:
        query = _active_draft(user.id)
    draft = (await db.execute(query)).scalars().first()
    if not draft:
        # Older clients send no ID; preserve their already-launched response.
        # Current clients always retry against the explicit selected Space above.
        if selected_id is None:
            live = (await db.execute(select(Space).where(
                Space.owner_user_id == user.id, Space.product == "yullo", Space.status == "live"
            ))).scalars().first()
            if live:
                return {"ok": True, "space_id": str(live.id), "handle": live.slug,
                        "status": "live", "public_path": f"/yullo/spaces/{live.id}"}
        raise HTTPException(status_code=404, detail="No active draft found.")
    if draft.status != "draft" and not (selected_id and draft.status == "live"):
        raise HTTPException(status_code=409, detail="This Space cannot be launched.")

    if not draft.slug or draft.slug.startswith("draft-"):
        raise HTTPException(status_code=400, detail="Invalid handle. Please reserve a handle before launching.")
        
    try:
        await publish_space(db, space_id=draft.id, owner_user_id=user.id)
        draft.handle_reserved_until = None
        config = await db.scalar(select(YulloConfig).where(YulloConfig.space_id == draft.id))
        if config and "onboarding_inputs" in (config.settings or {}):
            config.settings = {key: value for key, value in config.settings.items() if key != "onboarding_inputs"}
        user.onboarding_completed = True
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise e
        
    return {
        "ok": True,
        "space_id": str(draft.id),
        "handle": draft.slug,
        "status": "live",
        "public_path": f"/yullo/spaces/{draft.id}"
    }

@router.post("/generate-summary", response_model=GenerateSummaryResponse)
async def generate_summary(
    req: GenerateSummaryRequest, 
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db)
):
    if req.space_id:
        space = await db.scalar(select(Space).where(Space.id == req.space_id, Space.owner_user_id == user.id, Space.product == "yullo"))
        if not space:
            raise HTTPException(status_code=403, detail="Not authorized")
    result = await suggest_about(
        db,
        user_id=user.id,
        space_id=req.space_id,
        draft_website=req.website,
        override_name=req.name,
        client_sources=req.sources,
        history=req.history,
        user_message=req.user_message,
        draft_purpose=req.purpose,
        draft_category=req.category,
        category_source=req.category_source,
        draft_presence=req.presence,
        draft_description=req.description,
        description_source=req.description_source,
    )
    return GenerateSummaryResponse(
        status=result["status"],
        description=result.get("description"),
        category=result.get("category"),
        claims=result.get("claims", []),
        clarification=result.get("clarification"),
        candidate_match=result.get("candidate_match"),
        prompt_version=result.get("prompt_version", "v1"),
        input_fingerprint=result.get("input_fingerprint"),
        context_version=1
    )




@router.post("/spaces/{space_id}/sources/{source_id}/retry", response_model=SpaceSourceResponse)
async def retry_space_source(
    space_id: uuid.UUID,
    source_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    item = await db.get(KnowledgeBaseItem, source_id)
    if not item or item.space_id != space_id:
        raise HTTPException(status_code=404, detail="Source not found")
        
    space_check = await db.scalar(select(Space).where(Space.id == item.space_id, Space.owner_user_id == user.id, Space.product == "yullo"))
    if not space_check:
        raise HTTPException(status_code=403, detail="Not authorized")

    accepted = await SourceService().retry_source(
        db,
        user_id=user.id,
        space_id=item.space_id,
        item_id=item.id,
        idempotency_key=uuid.uuid4(),
    )
    item.ingestion_status = "processing"
    await db.commit()
    _enqueue_ingestion(accepted.job_id)
    return await SourceService().get_source(db, user_id=user.id, source_id=item.id)


@router.delete("/spaces/{space_id}")
async def delete_onboarding_space_endpoint(
    space_id: uuid.UUID,
    action: str = "archive",
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db)
):
    from app.yullo.services.persistence.identity import delete_or_archive_space
    return await delete_or_archive_space(db, space_id, user.id, action)
