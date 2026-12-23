from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import current_user
from app.yullo.schemas.knowledge import ReaderQuestion
from app.core.database import get_db
from app.models.user import User
from app.yullo.services.sources.resources import update_resource
from app.yullo.schemas.knowledge import PublicResourceUpdate, CleanupAlertResolveRequest, FactReviewRequest, SourceFactResponse, VectorChunksResponse
from app.yullo.services.sources.cleanup_alerts import list_cleanup_alerts, resolve_cleanup_alert
from app.yullo.services.sources.fact_review import list_source_facts, review_source_fact
from app.yullo.services.sources.vector_chunks import (
    get_space_vector_chunks,
)

router = APIRouter(prefix="/yullo/spaces", tags=["yullo-knowledge-review"])


@router.get("/{space_id}/knowledge-cleanup-alerts")
async def read_cleanup_alerts(
    space_id: UUID,
    status: str = Query("pending"),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_cleanup_alerts(
        db,
        user_id=user.id,
        space_id=space_id,
        status=status,
    )


@router.post("/{space_id}/knowledge-cleanup-alerts/{alert_id}/resolve")
async def resolve_cleanup_alert_route(
    space_id: UUID,
    alert_id: UUID,
    payload: CleanupAlertResolveRequest,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await resolve_cleanup_alert(
        db,
        user_id=user.id,
        space_id=space_id,
        alert_id=alert_id,
        action=payload.action,
        fact_ids=payload.fact_ids,
        entity_ids=payload.entity_ids,
        expected_revision=payload.expected_revision,
        acknowledge_unverified=payload.acknowledge_unverified,
    )
    await db.commit()
    return result


@router.get(
    "/{space_id}/sources/{source_id}/facts",
    response_model=list[SourceFactResponse],
)
async def read_source_facts(
    space_id: UUID,
    source_id: UUID,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    return await list_source_facts(db, user_id=user.id, space_id=space_id, source_id=source_id)


@router.patch(
    "/{space_id}/sources/{source_id}/facts/{fact_id}",
    response_model=SourceFactResponse,
)
async def update_source_fact_review(
    space_id: UUID,
    source_id: UUID,
    fact_id: UUID,
    payload: FactReviewRequest,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await review_source_fact(
        db,
        user_id=user.id,
        space_id=space_id,
        source_id=source_id,
        fact_id=fact_id,
        review_status=payload.review_status,
        expected_status=payload.expected_status,
    )
    await db.commit()
    return result


@router.get(
    "/{space_id}/vector-chunks",
    response_model=VectorChunksResponse,
)
async def read_space_vector_chunks(
    space_id: UUID,
    source_id: Optional[UUID] = Query(None, description="Optional source ID filter"),
    limit: int = Query(600, ge=1, le=2000, description="Max chunks to return"),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieve vector chunks, metadata, and extracted images from ChromaDB and Postgres for a Space.
    """
    return await get_space_vector_chunks(
        db,
        space_id=space_id,
        user_id=user.id,
        source_id=source_id,
        limit=limit,
    )


@router.patch("/{space_id}/sources/{source_id}/public-resource")
async def update_public_resource(space_id: UUID, source_id: UUID, payload: PublicResourceUpdate,
    response: Response, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return await update_resource(db, user_id=user.id, space_id=space_id, source_id=source_id, data=payload)


@router.post("/{space_id}/sources/{source_id}/appearance-cover")
async def link_source_cover(space_id: UUID, source_id: UUID, user: User = Depends(current_user),
                            db: AsyncSession = Depends(get_db)):
    from app.yullo.services.sources.fact_review import _require_owned_source
    from app.yullo.services.persistence.appearance_images import use_source_cover
    _, source = await _require_owned_source(db, user_id=user.id, space_id=space_id, source_id=source_id)
    await use_source_cover(db, user_id=user.id, space_id=space_id, source=source)
    await db.commit()
    return {"linked": True}


@router.get("/{space_id}/sources/{source_id}/pages/{page}/image")
async def source_page_image(space_id: UUID, source_id: UUID, page: int,
                            user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    import asyncio
    from pathlib import Path
    import fitz
    from fastapi import HTTPException
    from app.yullo.services.sources.fact_review import _require_owned_source
    from app.orchestra.ai.ingestion.storage import materialize

    _, source = await _require_owned_source(db, user_id=user.id, space_id=space_id, source_id=source_id)
    ext = Path(source.source_locator or source.title or "").suffix.lower()
    if source.item_type != "document" or page < 1 or ext not in {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif"}:
        raise HTTPException(404, "Source page unavailable")
    async with materialize(source.source_locator) as path:
        if ext == ".pdf":
            from app.yullo.services.sources.resources import render_menu_pdf
            data, count = await asyncio.to_thread(render_menu_pdf, path, page)
            mime = "image/png"
        else:
            if page != 1:
                raise HTTPException(404, "Source page unavailable")
            data = await asyncio.to_thread(path.read_bytes)
            mime = "image/" + ("jpeg" if ext == ".jpg" else ext[1:])
    return Response(data, media_type=mime, headers={"Cache-Control": "private, no-store", "X-Page-Count": str(count if ext == ".pdf" else 1),
                                                   "Access-Control-Expose-Headers": "X-Page-Count",
                                                   "X-Content-Type-Options": "nosniff"})

@router.post("/{space_id}/sources/{source_id}/region-question")
async def owner_region_question(space_id: UUID, source_id: UUID, body: ReaderQuestion,
                                user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    from app.core.rate_limit import enforce_rate_limit
    from app.yullo.services.sources.fact_review import _require_owned_source
    from app.yullo.services.sources.visual import answer_region
    _, source = await _require_owned_source(db, user_id=user.id, space_id=space_id, source_id=source_id)
    await enforce_rate_limit("owner_region_question", str(user.id), limit=8, window_sec=60)
    return await answer_region(source, body, db=db, owner_preview=True)
