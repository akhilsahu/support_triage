"""Explicit sharing of original sources, independent of Aura indexing and fact review."""
import logging
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from uuid import uuid5

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import ProgrammingError
from app.yullo.models.source_resource import YulloSourceResource
from app.orchestra.ai.ingestion.storage import materialize

from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseItem
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.services.spaces.hierarchy import require_live_branch

logger = logging.getLogger(__name__)


def resource_state(source, setting=None):
    return {"public_resource": bool(setting and setting.shared_source_version == (source.source_version or 1)),
            "resource_revision": setting.revision if setting else 0}


def resource_url(source):
    from app.config import settings
    return (f"{settings.FRONTEND_URL.rstrip('/')}/api/v1/yullo/public/spaces/{source.space_id}"
            f"/resources/{source.id}?version={source.source_version or 1}")


def missing_resource_table(error):
    original = error.orig
    return (getattr(original, "sqlstate", getattr(original, "pgcode", None)) == "42P01"
            and "yullo_source_resources" in str(original))


async def resource_settings(db, space_id):
    try:
        async with db.begin_nested():
            rows = (await db.scalars(select(YulloSourceResource).where(YulloSourceResource.space_id == space_id))).all()
        return {row.source_id: row for row in rows}
    except ProgrammingError as error:
        if not missing_resource_table(error):
            raise
        # Optional resource sharing cannot break ordinary source management before migration.
        return {}


def resource_kind(source):
    item_type = getattr(source, "item_type", None)
    if item_type == "url":
        return "link"
    if item_type in ("text", "qna"):
        return "note"
    extension = PurePosixPath(getattr(source, "source_locator", None) or getattr(source, "title", None) or "").suffix.lower()
    if extension in (".txt", ".md", ".markdown"):
        return "note"
    return "pdf" if extension == ".pdf" else "image" if extension in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif") else "file"


def original_blob_key(source):
    key = source.source_locator or ""
    if "/" not in key:
        key = f"{source.space_id}/{key}"
    path = PurePosixPath(key)
    if (not key or "\\" in key or path.is_absolute() or ".." in path.parts
            or not path.parts or path.parts[0] != str(source.space_id) or len(path.parts) < 2):
        raise HTTPException(404, "Resource not available")
    return key


def original_url(source):
    value = source.source_locator or source.content or ""
    try:
        url = urlsplit(value)
        if (url.scheme not in ("http", "https") or not url.hostname or url.username or url.password
                or any(ord(char) < 32 for char in value)):
            raise ValueError()
    except ValueError:
        raise HTTPException(404, "Resource not available") from None
    return value


async def update_resource(db, *, user_id, space_id, source_id, data, commit=True):
    # Lock Space before source, matching existing source mutations/deletion.
    owned = await db.scalar(select(Space.id).join(YulloSpace, YulloSpace.space_id == Space.id).where(
        Space.id == space_id, Space.owner_user_id == user_id, Space.product == "yullo",
    ).with_for_update(of=Space))
    if owned is None:
        raise HTTPException(404, "Source not found")
    source = await db.scalar(select(KnowledgeBaseItem).where(
        KnowledgeBaseItem.id == source_id, KnowledgeBaseItem.space_id == space_id,
    ).with_for_update().execution_options(populate_existing=True))
    if source is None:
        raise HTTPException(404, "Source not found")
    try:
        setting = await db.scalar(select(YulloSourceResource).where(
            YulloSourceResource.source_id == source_id, YulloSourceResource.space_id == space_id,
        ).with_for_update())
    except ProgrammingError as error:
        if not missing_resource_table(error):
            raise
        raise HTTPException(503, "Resource sharing is not available yet") from None
    current = resource_state(source, setting)
    if data.expected_source_version != (source.source_version or 1) or data.expected_revision != current["resource_revision"]:
        raise HTTPException(409, "Source changed. Refresh it before updating resource sharing.")
    if data.enabled:
        if resource_kind(source) == "link":
            original_url(source)
        elif source.item_type not in ("text", "qna") or source.source_locator:
            try:
                async with materialize(original_blob_key(source)) as path:
                    if not path.is_file():
                        raise FileNotFoundError()
            except FileNotFoundError:
                raise HTTPException(422, "The original file is no longer available to share") from None
        elif not source.content:
            raise HTTPException(422, "This source has no original content to share")
    if setting is None:
        setting = YulloSourceResource(source_id=source_id, space_id=space_id, source_kb_id=source.kb_id, revision=1)
        db.add(setting)
    else:
        setting.revision += 1
    setting.shared_source_version = (source.source_version or 1) if data.enabled else None
    from app.yullo.services.persistence.common import finalize_space_mutation
    await finalize_space_mutation(db, user_id=user_id, space_id=space_id,
        public_content_changed=True, operation_key="source.resource.update")
    if commit:
        await db.commit()
    else:
        await db.flush()
    logger.info("yullo.resource.sharing_updated", extra={"space_id": str(space_id), "source_id": str(source_id), "enabled": data.enabled})
    return resource_state(source, setting)


def _source_query(space_id):
    return select(KnowledgeBaseItem).join(KnowledgeBase, KnowledgeBase.id == KnowledgeBaseItem.kb_id).where(
        KnowledgeBaseItem.space_id == space_id, KnowledgeBase.space_id == space_id, KnowledgeBase.active.is_(True),
    )


async def only_unreadable_links(db, space_id):
    statuses = (await db.execute(_source_query(space_id).with_only_columns(
        KnowledgeBaseItem.item_type, KnowledgeBaseItem.ingestion_status
    ).where(KnowledgeBaseItem.ingestion_status != "stored").distinct())).all()
    return bool(statuses) and all(kind == "url" and status in {"unavailable", "failed", "insufficient_context"}
                                  for kind, status in statuses)


async def has_pending_sources(db, space_id):
    pending = _source_query(space_id).where(KnowledgeBaseItem.ingestion_status.in_(
        ("uploaded", "queued", "pending", "parsing_preview", "processing")
    ))
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
    from app.yullo.services.sources.service import public_source_asset
    for item in (await db.scalars(pending)).all():
        meta = item.source_metadata or {}
        media = meta.get('dining_media') or {}
        usable = media.get('menus') or (media.get('photos') and media.get('details'))
        if not (item.item_type == 'url' and usable and media.get('version') == (item.source_version or 1)
                and meta.get('indexing_status') == 'done' and active_chunk_doc_id(item) and public_source_asset(meta)):
            return True
    return False


async def gallery_videos(db, space_id):
    """Caller has authorized the visitor or owner. Only explicitly shared current links qualify."""
    from app.orchestra.ai.knowledge.retrieval.images_retrieval import safe_image_url
    from app.yullo.services.sources.service import public_source_asset
    from app.yullo.schemas.appearance import GalleryVideo

    query = _source_query(space_id).join(YulloSourceResource, YulloSourceResource.source_id == KnowledgeBaseItem.id).where(
        YulloSourceResource.space_id == space_id, KnowledgeBaseItem.item_type == "url",
        YulloSourceResource.shared_source_version == KnowledgeBaseItem.source_version,
    ).order_by(KnowledgeBaseItem.created_at, KnowledgeBaseItem.id)
    try:
        async with db.begin_nested():
            sources = (await db.scalars(query)).all()
    except ProgrammingError as error:
        if missing_resource_table(error):
            return []
        raise

    videos = {}
    for source in sources:
        meta = source.source_metadata or {}
        original = safe_image_url(source.source_locator)
        if not original or not public_source_asset(meta):
            continue
        direct = urlsplit(original).path.lower().endswith((".mp4", ".webm", ".m4v", ".ogv"))
        assets = meta.get("assets") or {}
        current = meta.get("source_version") == (source.source_version or 1)
        if current:
            for image in assets.get("images") or []:
                if not isinstance(image, dict) or not public_source_asset(image) or image.get("instagram_kind") != "reel":
                    continue
                post = safe_image_url(image.get("destination_url"))
                video = safe_image_url(image.get("video_url"))
                poster = safe_image_url(image.get("url"))
                if post and video and poster and urlsplit(video).scheme == "https":
                    videos[post] = GalleryVideo(id=str(uuid5(source.id, post)), title=image.get("title") or "Reel",
                                                url=video, sourceUrl=post, poster=poster)
        url = original if direct else None
        if not direct and current:
            url = safe_image_url(assets.get("primary_video_url"))
        if not url or urlsplit(url).scheme != "https" or url in videos:
            continue
        poster = safe_image_url(meta.get("preview_image_url")) if current else None
        if poster and any(image.get("url") == poster and not public_source_asset(image)
                          for image in assets.get("images") or [] if isinstance(image, dict)):
            poster = None
        videos[url] = GalleryVideo(id=str(source.id), title=source.title or "Film", url=url,
                                   sourceUrl=original, poster=poster)
    return list(videos.values())


async def list_public_resources(db, space_id):
    await require_live_branch(db, space_id)
    return await shared_resources(db, space_id)


def _page_count(source):
    count = (source.source_metadata or {}).get("page_count")
    return {"pageCount": count} if type(count) is int and count > 0 else {}


async def shared_resources(db, space_id):
    """Caller authorizes the Space; include only explicitly shared current versions."""
    settings = await resource_settings(db, space_id)
    if not settings:
        return []
    rows = (await db.scalars(_source_query(space_id).order_by(KnowledgeBaseItem.created_at, KnowledgeBaseItem.id))).all()
    result = []
    for source in rows:
        if not resource_state(source, settings.get(source.id))["public_resource"]:
            continue
        kind = resource_kind(source)
        try:
            if kind == "link":
                original_url(source)
            elif source.source_locator:
                original_blob_key(source)
            elif not source.content:
                continue
        except HTTPException:
            continue
        result.append({**_page_count(source), "id": str(source.id), "title": source.title or "Resource", "kind": kind,
            "href": f"/api/v1/yullo/public/spaces/{space_id}/resources/{source.id}?version={source.source_version or 1}"})
    return result


async def get_public_resource(db, space_id, source_id, version):
    await require_live_branch(db, space_id)
    source = await db.scalar(_source_query(space_id).where(KnowledgeBaseItem.id == source_id))
    settings = await resource_settings(db, space_id)
    if source is None or not resource_state(source, settings.get(source.id))["public_resource"] or (source.source_version or 1) != version:
        raise HTTPException(404, "Resource not available")
    return source

def menu_title(title):
    import re
    return bool(re.search(r"(?:^|[^a-z])menus?(?:$|[^a-z])", (title or "").casefold()))


async def reader_resources(db, space_id, selected_ids=(), *, owner_preview=False):
    if owner_preview:
        # The Appearance service authorizes the owner before requesting this catalog.
        rows = await db.scalars(_source_query(space_id).order_by(KnowledgeBaseItem.created_at, KnowledgeBaseItem.id))
        settings = await resource_settings(db, space_id)
        files = []
        for source in rows:
            kind = resource_kind(source)
            if source.item_type != "document" or not source.source_locator or kind not in {"pdf", "image"}:
                continue
            try:
                original_blob_key(source)
            except HTTPException:
                continue
            files.append({**resource_state(source, settings.get(source.id)), "source_version": source.source_version or 1, **_page_count(source), "id": str(source.id), "title": source.title or "Resource", "kind": kind,
                "href": f"/api/v1/yullo/spaces/{space_id}/sources/{source.id}/pages/1/image?version={source.source_version or 1}"})
    else:
        files = [item for item in await shared_resources(db, space_id) if item["kind"] in {"image", "pdf"}]
    if selected_ids:
        from app.yullo.models.appearance_asset import YulloAppearanceAsset as Asset
        rows = await db.scalars(select(Asset).where(Asset.space_id == space_id,
            Asset.status == "active", Asset.id.in_(selected_ids)))
        files.extend({"id": str(asset.id), "title": asset.alt_text or asset.filename, "kind": "image",
                      "href": f"/api/v1/yullo/public/assets/{asset.id}"} for asset in rows)
    return files


def render_menu_pdf(path, page):
    import fitz
    with fitz.open(path) as doc:
        if not 1 <= page <= len(doc):
            raise HTTPException(404, "Page unavailable")
        sheet = doc[page - 1]
        scale = min(3, 2400 / max(sheet.rect.width, sheet.rect.height, 1))
        return sheet.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png"), len(doc)
