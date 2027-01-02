from __future__ import annotations

import logging
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.yullo.services.entities.presentation import public_link_labels, public_profile_links
from app.yullo.services.sources.resources import gallery_videos, has_pending_sources, only_unreadable_links, reader_resources
from app.yullo.services.spaces.appearance_sections import resolve_section_items
from app.yullo.services.spaces.hierarchy import public_subspace_cards, recent_public_posts, upcoming_public_child_events
from app.yullo.schemas.spaces import saved_type_label
from app.models.space import Space
from app.models.yullo_config import YulloConfig
from app.models.yullo_space import YulloSpace
from app.yullo.models.appearance_asset import YulloAppearanceAsset
from app.yullo.schemas.appearance import (
    AppearanceSpaceSummary,
    AppearanceUpdateRequest,
    PresentationSource,
    SpacePresentationConfig,
    default_presentation_config,
)
from app.orchestra.ai.appearance_preview.asset_persistence import list_assets, list_source_extracted_assets
from app.yullo.services.persistence.common import finalize_space_mutation
from app.orchestra.ai.appearance_preview.images import (
    applied_preview, load_appearance_images, resolve_preview_images,
)
from app.orchestra.ai.appearance_preview.evidence import (
    chunk_reference_key, eligible_preview_chunks, existing_section_context,
    item_is_duplicate, retrieve_preview_passages,
)

from pydantic import ValidationError
from app.models.yullo_space_entity import YulloSpaceEntity
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseItem
from app.orchestra.ai.db_utils.get_facts import get_authoritative_facts
from app.yullo.config.appearance import get_appearance_runtime_config
from app.orchestra.ai.appearance_preview.generation import PreviewGenerationContext, generate_preview
from app.yullo.schemas.appearance_preview import (
    AppearancePreviewContent,
    AppearancePreviewRequest,
    AppearancePreviewResponse,
    PreviewContentSource,
    AppearancePreviewSection,
    AppearancePreviewItem,
    AppearanceEditorResponse,
    AppearanceRebuildLayoutResponse,
)
from app.yullo.services.entities.service import public_entity_predicates
from app.yullo.services.entities.payloads import public_entity_summary
from app.yullo.services.entities.presentation import product_catalog, managed_page_records, filter_extracted_cards, public_page_details, owner_preview_booking_links, owner_preview_page_details
from app.yullo.services.entities.service import get_public_entities
from app.orchestra.ai.prompts.yullo.industry import with_guidance
from app.orchestra.ai.appearance_preview.prompts import PREVIEW_SYSTEM_PROMPT as SYSTEM_PROMPT

logger = logging.getLogger(__name__)


async def _owned_space(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    lock: bool = False,
) -> tuple[Space, YulloSpace, YulloConfig | None]:
    statement = (
        select(Space, YulloSpace, YulloConfig)
        .join(YulloSpace, YulloSpace.space_id == Space.id)
        .outerjoin(YulloConfig, YulloConfig.space_id == Space.id)
        .where(
            Space.id == space_id,
            Space.owner_user_id == user_id,
            Space.product == "yullo",
        )
    )
    if lock:
        # Match finalize_space_mutation's lock order before locking editor settings.
        await db.scalar(select(Space.id).where(
            Space.id == space_id, Space.owner_user_id == user_id, Space.product == "yullo",
        ).with_for_update())
        statement = statement.with_for_update(of=YulloSpace).execution_options(populate_existing=True)
    row = (await db.execute(statement)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Yullo Space not found")
    return row[0], row[1], row[2]


def _parse_config(yullo_space: YulloSpace) -> SpacePresentationConfig:
    if not yullo_space.appearance_config:
        return default_presentation_config(yullo_space.purpose, is_subspace=yullo_space.parent_space_id is not None)
    try:
        return SpacePresentationConfig.model_validate(yullo_space.appearance_config)
    except Exception:
        logger.warning(
            "yullo.appearance.invalid_saved_config",
            extra={"space_id": str(yullo_space.space_id)},
        )
        return default_presentation_config(yullo_space.purpose, is_subspace=yullo_space.parent_space_id is not None)


def _space_summary(
    space: Space,
    yullo_space: YulloSpace,
    yullo_config: YulloConfig | None,
    public_entities=(),
    owner_entities=(),
) -> AppearanceSpaceSummary:
    identity = ((yullo_config.settings or {}).get("identity") or {}) if yullo_config else {}
    return AppearanceSpaceSummary(
        previewPageDetails=owner_preview_page_details(
            owner_entities, space_type=yullo_space.space_type, space_name=space.display_name,
        ) if yullo_space.parent_space_id or any(row.entity_type == 'location' for row in owner_entities) else None,
        previewBookingLinks=owner_preview_booking_links(owner_entities),
        promptStarters=identity.get("prompt_starters") or [],
        **public_page_details(public_entities, space_type=yullo_space.space_type, space_name=space.display_name, is_subspace=yullo_space.parent_space_id is not None),
        subspaceFields=identity.get("subspace_fields") if yullo_space.parent_space_id else None,
        isSubspace=yullo_space.parent_space_id is not None,
        id=space.id,
        displayName=space.display_name,
        slug=space.slug,
        status=space.status,
        purpose=yullo_space.purpose or space.purpose or "business",
        category=identity.get("category") or identity.get("subtype"),
        description=identity.get("description"),
        logoUrl=space.logo_url,
    )


async def _initial_layout_complete(db, space_id, settings, config, draft):
    if config.presentation_source != PresentationSource.default:
        return True
    # Recover only untouched empty layouts generated before the readiness check.
    if (draft and draft.config.presentation_source == PresentationSource.aura
            and not draft.preview_content.sections and not settings.get("appearance_applied_sections")
            and settings.get("appearance_initial_layout_version") != 2):
        available = select(KnowledgeBaseItem.id).join(KnowledgeBase, KnowledgeBase.id == KnowledgeBaseItem.kb_id).where(
            KnowledgeBase.space_id == space_id, KnowledgeBase.active.is_(True),
            KnowledgeBaseItem.space_id == space_id, KnowledgeBaseItem.ingestion_status == "ready",
        )
        if await db.scalar(select(available.exists())):
            return False
    return bool(settings.get("appearance_initialized") or draft)


async def get_appearance(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
) -> AppearanceEditorResponse:
    space, yullo_space, yullo_config = await _owned_space(
        db, user_id=user_id, space_id=space_id
    )
    owner_entities = list((await db.scalars(select(YulloSpaceEntity).where(
        YulloSpaceEntity.space_id == space_id,
        YulloSpaceEntity.entity_type.in_(("action", "event", "location")),
        YulloSpaceEntity.is_active.is_(True),
        YulloSpaceEntity.review_status.in_(("owner_confirmed", "source_authoritative")),
    ).order_by(YulloSpaceEntity.sort_order, YulloSpaceEntity.id))).all())
    config = _parse_config(yullo_space)
    assets = await list_assets(db, user_id=user_id, space_id=space_id)
    settings = (yullo_config.settings or {}) if yullo_config else {}
    draft = _parse_editor_draft(settings, space_id=space_id)
    initialized = await _initial_layout_complete(db, space_id, settings, config, draft)
    if draft:
        # Persisted drafts remain candidates: recheck current disclosure policy on every read.
        context = await collect_preview_context(db, user_id=user_id, space_id=space_id)
        facts = await collect_preview_facts(db, space_id)
        entity_ids = {entity["id"] for entity in context.entities}
        fact_ids = {fact["id"] for fact in facts}
        chunk_ids = await eligible_preview_chunks(db, space_id=space_id, contents=[draft.preview_content])
        for section in draft.preview_content.sections:
            section.items = [item for item in section.items if item_has_eligible_support(item, entity_ids, fact_ids, chunk_ids)]
        draft.preview_content.sections = [section for section in draft.preview_content.sections if section.items]
        draft.preview_content = await resolve_preview_images(db, space_id=space_id, content=draft.preview_content)
        draft.grounded_entity_ids = sorted({
            item.source_entity_id for section in draft.preview_content.sections
            for item in section.items if item.source_entity_id
        })
        if draft.config.hero.asset_id and draft.config.hero.asset_id not in {asset.id for asset in assets}:
            draft.config.hero.asset_id = None
    managed, overridden = await managed_page_records(db, space_id)
    if draft:
        draft.preview_content = filter_extracted_cards(draft.preview_content, managed, overridden)
    public_records = await get_public_entities(db, space_id, entity_types=("action", "event", "location", "offering"))
    summary = _space_summary(space, yullo_space, yullo_config,
                             [row for row in public_records if str(row.id) not in overridden],
                             [row for row in owner_entities if str(row.id) not in overridden])
    from app.yullo.services.sources.providers.socials.avatar import space_logo
    identity = ((yullo_config.settings or {}).get("identity") or {}) if yullo_config else {}
    summary.catalog = await product_catalog(db, space_id, public_records, preview=True)
    summary.social_links = await public_profile_links(db, space_id, identity)
    summary.profile_link_labels = public_link_labels(identity, summary.social_links)
    summary.logo_url = await space_logo(db, space, summary.purpose)
    if summary.purpose == "creator" and not summary.description:
        from .renderengine.creator import creator_bio
        summary.description = await creator_bio(db, space_id)
    if summary.page_details:
        summary.page_details.type_label = saved_type_label(yullo_space.space_type, yullo_config.settings if yullo_config else None)
    from app.yullo.schemas.appearance import ReaderResource
    summary.reader_resources = [ReaderResource.model_validate(row) for row in await reader_resources(db, space_id, owner_preview=True)]
    from app.orchestra.ai.appearance_preview.renderengine.dining import dining_media
    summary.dining_media = await dining_media(db, space_id, managed=managed)
    summary.gallery_videos = await gallery_videos(db, space_id)
    summary.section_pages = await public_subspace_cards(db, space, yullo_space, for_sections=True)
    summary.subspace_cards = summary.section_pages[:12]
    summary.recent_posts = await recent_public_posts(db, space, yullo_space)
    summary.upcoming_events = await upcoming_public_child_events(
        db, space_id, parent_slug=space.slug, is_subspace=yullo_space.parent_space_id is not None,
    )
    return AppearanceEditorResponse(
        space=summary,
        publishedConfig=config,
        effectiveConfig=draft.config if draft else config,
        recommendation=None,
        assets=assets,
        revision=yullo_space.context_version,
        editorDraft=draft,
        appearanceInitialized=initialized,
        unreadableLinks=await only_unreadable_links(db, space_id),
        waitingForKnowledge=not initialized and await has_pending_sources(db, space_id),
    )


def _parse_editor_draft(settings: dict, *, space_id: UUID) -> AppearanceRebuildLayoutResponse | None:
    raw = settings.get("appearance_editor_draft")
    if not raw:
        return None
    try:
        return AppearanceRebuildLayoutResponse.model_validate(raw)
    except ValidationError:
        logger.warning("yullo.appearance.invalid_editor_draft", extra={"space_id": str(space_id)})
        return None


async def _locked_editor_settings(db: AsyncSession, *, space_id: UUID) -> YulloConfig:
    # Called only after the owner/product check and Space appearance lock.
    config = await db.scalar(select(YulloConfig).where(
        YulloConfig.space_id == space_id,
    ).with_for_update().execution_options(populate_existing=True))
    if not config:
        # Older Spaces may have an appearance without a product settings row yet.
        config = YulloConfig(space_id=space_id, settings={})
        db.add(config)
        await db.flush()
    return config


async def initialize_appearance(
    db: AsyncSession, *, user_id: UUID, space_id: UUID,
) -> AppearanceEditorResponse:
    # Serialize first visits across tabs; a second request reads the committed draft.
    space, yullo_space, _ = await _owned_space(db, user_id=user_id, space_id=space_id, lock=True)
    config = await _locked_editor_settings(db, space_id=space_id)
    settings = dict(config.settings or {})
    initial_config = _parse_config(yullo_space)
    if await _initial_layout_complete(db, space_id, settings, initial_config, _parse_editor_draft(settings, space_id=space_id)):
        return await get_appearance(db, user_id=user_id, space_id=space_id)

    from app.orchestra.ai.appearance_preview.generate_appearance_suggestions import rebuild_space_layout

    if await has_pending_sources(db, space_id) or await only_unreadable_links(db, space_id):
        return await get_appearance(db, user_id=user_id, space_id=space_id)

    draft = await rebuild_space_layout(db, user_id=user_id, space_id=space_id,
                                       current_config=initial_config, initialize=True)
    context = await collect_preview_context(db, user_id=user_id, space_id=space_id)
    facts = await collect_preview_facts(db, space_id)
    draft.preview_content = merge_applied_sections(
        draft.preview_content, settings, {entity["id"] for entity in context.entities},
        {fact["id"] for fact in facts},
        await eligible_preview_chunks(db, space_id=space_id, contents=[applied_preview(settings)]),
    )
    settings["appearance_editor_draft"] = draft.model_dump(mode="json", by_alias=True)
    settings["appearance_initial_layout_version"] = 2
    settings["appearance_initialized"] = True
    config.settings = settings
    await db.flush()
    await finalize_space_mutation(
        db, user_id=user_id, space_id=space_id, public_content_changed=False,
        operation_key=f"appearance.initialize:{space_id}",
    )
    await db.flush()
    # Only the untouched first design can become the private baseline automatically.
    if (space.status == "draft" and yullo_space.published_at is None
            and not settings.get("appearance_applied_sections")
            and draft.preview_content.sections
            and all(item.source == "grounded" for section in draft.preview_content.sections for item in section.items)):
        await _save_initial_design(db, user_id=user_id, space_id=space_id,
                                   revision=yullo_space.context_version, draft=draft)
    logger.info("yullo.appearance.initialized", extra={"space_id": str(space_id), "user_id": str(user_id)})
    return await get_appearance(db, user_id=user_id, space_id=space_id)


async def _save_initial_design(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, revision: int, draft: AppearanceRebuildLayoutResponse,
) -> None:
    # Keep the generated draft intact if any section fails normal save checks.
    try:
        async with db.begin_nested():
            await update_appearance(db, user_id=user_id, space_id=space_id,
                                    request=AppearanceUpdateRequest(config=draft.config, expectedRevision=revision))
            for section in draft.preview_content.sections:
                await apply_appearance_preview_section(db, user_id=user_id, space_id=space_id, section=section)
    except HTTPException as exc:
        if exc.status_code != 422:
            raise
        logger.info("yullo.appearance.initial_review_needed", extra={"space_id": str(space_id)})


async def set_reviews_enabled(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, revision: int, enabled: bool,
) -> None:
    space, profile, editor = await _owned_space(db, user_id=user_id, space_id=space_id, lock=True)
    if not space.active or space.status == "archived":
        raise HTTPException(404, "Space unavailable.")
    if profile.context_version != revision:
        raise HTTPException(409, "Appearance changed. Refresh and try again.")

    # Saving the full editor draft here could publish unrelated layout edits.
    config = profile.appearance_config or _parse_config(profile).model_dump(mode="json", by_alias=True)
    updated = {**config, "reviewsEnabled": enabled}
    updated.pop("reviews_enabled", None)
    try:
        SpacePresentationConfig.model_validate(updated)
    except ValueError as exc:
        raise HTTPException(422, "Check the saved layout in Appearance.") from exc
    profile.appearance_config = updated
    if editor:
        editor = await _locked_editor_settings(db, space_id=space_id)
        settings = dict(editor.settings or {})
        draft = settings.get("appearance_editor_draft")
        if isinstance(draft, dict) and isinstance(draft.get("config"), dict):
            draft_config = {**draft["config"], "reviewsEnabled": enabled}
            draft_config.pop("reviews_enabled", None)
            settings["appearance_editor_draft"] = {**draft, "config": draft_config}
            editor.settings = settings
    await db.flush()
    await finalize_space_mutation(
        db, user_id=user_id, space_id=space_id, public_content_changed=True,
        operation_key=f"appearance.reviews:{space_id}:{revision}",
    )


async def update_appearance(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    request: AppearanceUpdateRequest,
) -> AppearanceEditorResponse:
    _space, yullo_space, _config = await _owned_space(
        db, user_id=user_id, space_id=space_id, lock=True
    )
    if yullo_space.context_version != request.expected_revision:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "stale_revision",
                "message": "Appearance changed in another session.",
                "current_revision": yullo_space.context_version,
            },
        )

    config = request.config.model_copy(
        update={"presentation_source": PresentationSource.owner}
    )
    if config.custom_sections:
        await resolve_section_items(db, _space, yullo_space, config.custom_sections, publishing=True)
    if config.reader and config.reader.ids:
        ids = [str(value) for value in config.reader.ids]
        choices = {row["id"]: row for row in await reader_resources(db, space_id, config.reader.ids, owner_preview=True)}
        if len(set(ids)) != len(ids) or any(key not in choices for key in ids):
            raise HTTPException(422, "Choose available files from this Space")
        if len(ids) > 1 and any(choices[key]["kind"] == "pdf" for key in ids):
            raise HTTPException(422, "Choose one PDF or a sequence of photos")
        selected = choices[ids[0]]
        if config.reader.opening_page > 1 and (selected["kind"] != "pdf" or
                (selected.get("pageCount") and config.reader.opening_page > selected["pageCount"])):
            raise HTTPException(422, "Choose an opening page in the selected PDF")
    if config.gallery_video_ids:
        eligible_films = {film.id for film in await gallery_videos(db, space_id)}
        if any(str(fid) not in eligible_films for fid in config.gallery_video_ids):
            raise HTTPException(status_code=422, detail="Selected portfolio film is unavailable")
    if config.hero.asset_id:
        asset_exists = await db.scalar(
            select(YulloAppearanceAsset.id).where(
                YulloAppearanceAsset.id == config.hero.asset_id,
                YulloAppearanceAsset.space_id == space_id,
                YulloAppearanceAsset.status == "active",
            )
        )
        if not asset_exists:
            extracted = await list_source_extracted_assets(db, space_id=space_id, public_only=True)
            if not any(ext.id == config.hero.asset_id for ext in extracted):
                raise HTTPException(status_code=422, detail="Selected appearance image is unavailable")
    yullo_space.appearance_config = config.model_dump(mode="json", by_alias=True)
    editor_config = await _locked_editor_settings(db, space_id=space_id)
    settings = dict(editor_config.settings or {})
    draft = _parse_editor_draft(settings, space_id=space_id)
    if draft and draft.preview_content.sections and not request.discard_editor_draft:
        draft.config = config
        settings["appearance_editor_draft"] = draft.model_dump(mode="json", by_alias=True)
    else:
        settings.pop("appearance_editor_draft", None)
    settings["appearance_initialized"] = True
    editor_config.settings = settings
    await db.flush()
    await finalize_space_mutation(
        db,
        user_id=user_id,
        space_id=space_id,
        public_content_changed=True,
        operation_key=f"appearance.update:{space_id}:{request.expected_revision}",
    )
    await db.flush()
    logger.info(
        "yullo.appearance.updated",
        extra={"space_id": str(space_id), "user_id": str(user_id)},
    )
    return await get_appearance(db, user_id=user_id, space_id=space_id)


async def apply_saved_appearance(db: AsyncSession, *, user_id: UUID, space_id: UUID) -> None:
    """Apply the stored editor draft within the caller's publication transaction."""
    space, yullo_space, _ = await _owned_space(db, user_id=user_id, space_id=space_id, lock=True)
    if space.status == "live":
        return
    editor_config = await _locked_editor_settings(db, space_id=space_id)
    draft = _parse_editor_draft(editor_config.settings or {}, space_id=space_id)
    if draft is None:
        if (editor_config.settings or {}).get("appearance_editor_draft"):
            raise HTTPException(422, "The saved appearance could not be read. Open Studio to review it.")
        return
    await update_appearance(
        db, user_id=user_id, space_id=space_id,
        request=AppearanceUpdateRequest(config=draft.config, expectedRevision=yullo_space.context_version),
    )
    for section in draft.preview_content.sections:
        await apply_appearance_preview_section(db, user_id=user_id, space_id=space_id, section=section)


async def collect_preview_facts(db: AsyncSession, space_id: UUID) -> list[dict]:
    """Reuse the canonical fact lifecycle policy for this Space's active knowledge."""
    kb_ids = (await db.scalars(select(KnowledgeBase.id).where(
        KnowledgeBase.space_id == space_id, KnowledgeBase.active.is_(True)
    ))).all()
    facts = []
    for kb_id in kb_ids:
        for fact in await get_authoritative_facts(db, space_id, kb_id, product='yullo'):
            facts.append({"id": str(fact.id), "subject": fact.subject, "label": fact.label,
                          "value": fact.value, "note": fact.note})
    return sorted(facts, key=lambda fact: fact["id"])


def item_has_eligible_support(item: AppearancePreviewItem, entity_ids: set[str], fact_ids: set[str], chunk_ids=None) -> bool:
    if item.source == PreviewContentSource.example:
        return not item.source_chunks
    return (
        item.source.value == "grounded"
        and bool(item.source_entity_id or item.source_fact_ids or item.source_chunks)
        and (not item.source_entity_id or item.source_entity_id in entity_ids)
        and all(str(fact_id) in fact_ids for fact_id in item.source_fact_ids)
        and all(chunk_reference_key(ref) in (chunk_ids or set()) for ref in item.source_chunks)
    )


async def collect_preview_context(
    db: AsyncSession, *, user_id: UUID, space_id: UUID
) -> PreviewGenerationContext:
    space, yullo_space, yullo_config = await _owned_space(
        db, user_id=user_id, space_id=space_id,
    )

    identity = ((yullo_config.settings or {}).get("identity") or {}) if yullo_config else {}

    entity_rows = (
        await db.scalars(
            select(YulloSpaceEntity)
            .where(
                *public_entity_predicates(space_id),
                YulloSpaceEntity.entity_type.in_(("offering", "portfolio_item", "location", "event", "action")),
            )
            .order_by(YulloSpaceEntity.sort_order.asc().nulls_last(), YulloSpaceEntity.id.asc())
        )
    ).all()

    projected_entities = [public_entity_summary(entity) for entity in entity_rows]

    return PreviewGenerationContext(
        space_name=space.display_name,
        space_purpose=yullo_space.purpose or space.purpose or "business",
        space_category=identity.get("category") or identity.get("subtype"),
        space_description=identity.get("description"),
        has_logo=bool(space.logo_url),
        entities=projected_entities,
    )


def build_deterministic_landing_content(entities: list[dict]) -> AppearancePreviewContent:
    """Group confirmed public entities without an LLM for the published page."""
    section_items: dict[str, list[dict]] = {
        "services": [],
        "products": [],
        "portfolio": [],
        "location": [],
        "featured": [],
    }
    for entity in entities:
        entity_type = entity["type"]
        section_type = None
        if entity_type == "offering":
            section_type = "products" if entity.get("kind") == "product" else "services"
        elif entity_type == "portfolio_item":
            section_type = "portfolio"
        elif entity_type == "location":
            section_type = "location"
        elif entity_type in ("event", "action"):
            section_type = "featured"
        if not section_type or len(section_items[section_type]) >= 4:
            continue
        section_items[section_type].append(
            {
                "key": f"{section_type}:{entity['id']}",
                "title": entity["title"][:120],
                "description": entity.get("description")[:240] if entity.get("description") else None,
                "meta": entity.get("meta")[:100] if entity.get("meta") else None,
                "source": "grounded",
                "sourceEntityId": entity["id"],
            }
        )

    headings = {
        "services": "Services",
        "products": "Products",
        "portfolio": "Selected work",
        "location": "Location",
        "featured": "Featured",
    }
    return AppearancePreviewContent.model_validate(
        {
            "schemaVersion": 1,
            "sections": [
                {"type": section_type, "heading": headings[section_type], "items": items}
                for section_type, items in section_items.items()
                if items
            ],
        }
    )


def _card_signature(*fields):
    # Retain no deleted source text in the incoming file’s metadata.
    from hashlib import sha256
    return sha256(repr(fields).encode()).hexdigest()


def _card_text(fact, kind):
    if kind == "plot":
        from app.orchestra.ai.appearance_preview.generate_appearance_suggestions import plot_areas
        rows = plot_areas([dict(id=str(fact.id), subject=fact.subject, label=fact.label, value=fact.value)])
        return (rows[0]["plot"], "Area · " + rows[0]["area"]) if rows else None
    return (f"{fact.subject} · {fact.label}", " · ".join(filter(None, [fact.value, fact.note])))


async def capture_source_cards(db, source):
    """Only carry untouched single-fact templates across source replacement."""
    from app.models.kb_fact import KBFact
    settings = await db.scalar(select(YulloConfig.settings).where(YulloConfig.space_id == source.space_id))
    refs = {}
    for section in applied_preview(settings or {}).sections:
        for card in section.items:
            kind = card.key.partition(":")[0]
            if (kind in {"fact", "plot"} and len(card.source_fact_ids) == 1
                    and card.key == f"{kind}:{card.source_fact_ids[0]}" and not card.source_chunks
                    and not card.source_entity_id and not card.meta and not card.image_url and not card.asset_id):
                refs[card.source_fact_ids[0]] = (kind, card)
    if not refs:
        return {}
    rows = await db.scalars(select(KBFact).where(
        KBFact.space_id == source.space_id, KBFact.source_item_id == source.id,
        KBFact.id.in_(refs), KBFact.source_version == source.source_version,
        KBFact.review_status == "source_authoritative", KBFact.superseded_by_id.is_(None),
    ))
    bindings = {}
    for row in rows:
        kind, card = refs[row.id]
        if _card_text(row, kind) == (card.title, card.description):
            bindings[card.key] = [_card_signature(row.subject, row.label), _card_signature(card.title, card.description)]
    return bindings


async def refresh_source_cards(db, source, bindings):
    """Match within the replacement only and recheck current visibility and owner wording."""
    if not bindings:
        return
    await db.flush()
    facts = await get_authoritative_facts(db, source.space_id, source.kb_id, product="yullo")
    settings_row = await _locked_editor_settings(db, space_id=source.space_id)
    settings = dict(settings_row.settings or {})
    sections = dict(settings.get("appearance_applied_sections") or {})
    changed = False
    for section in applied_preview(settings).sections:
        updated = False
        for card in section.items:
            binding = bindings.get(card.key)
            if not binding or binding[1:] != [_card_signature(card.title, card.description)]:
                continue
            matches = [f for f in facts if f.source_item_id == source.id and
                       f.source_version == source.source_version and _card_signature(f.subject, f.label) == binding[0]]
            if len(matches) != 1 or matches[0].review_status != "source_authoritative":
                continue
            fact = matches[0]
            kind, _, old_id = card.key.partition(":")
            if list(map(str, card.source_fact_ids)) != [old_id] or card.meta or card.asset_id or card.image_url or card.source_chunks or card.source_entity_id:
                continue
            text = _card_text(fact, kind)
            if not text or len(text[1]) > 240:
                continue
            card.title, card.description = text
            card.key = f"{kind}:{fact.id}"
            card.source_fact_ids = [fact.id]
            updated = True
        if updated:
            sections[section.type.value] = section.model_dump(mode="json", by_alias=True)
            changed = True
    if changed:
        settings_row.settings = {**settings, "appearance_applied_sections": sections}


def merge_applied_sections(
    content: AppearancePreviewContent,
    settings: dict | None,
    eligible_entity_ids: set[str],
    eligible_fact_ids: set[str] | None = None,
    eligible_chunk_ids: set[tuple] | None = None,
) -> AppearancePreviewContent:
    """Overlay owner-applied wording while its supporting entities stay public."""
    raw = (settings or {}).get("appearance_applied_sections") or {}
    by_type = {section.type.value: section for section in content.sections}
    for section_type, value in raw.items():
        try:
            section = AppearancePreviewSection.model_validate(value)
        except ValidationError:
            continue
        if section.type.value != section_type:
            continue
        section.items = [
            item for item in section.items
            if item_has_eligible_support(item, eligible_entity_ids, eligible_fact_ids or set(), eligible_chunk_ids)
        ]
        if section.items:
            by_type[section_type] = section
        else:
            by_type.pop(section_type, None)
    ordered_types = [section.type.value for section in content.sections]
    ordered_types.extend(key for key in raw if key not in ordered_types)
    return AppearancePreviewContent(
        schemaVersion=1,
        sections=[by_type[key] for key in ordered_types if key in by_type],
    )


async def apply_appearance_preview_section(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, section: AppearancePreviewSection
) -> AppearancePreviewContent:
    await _owned_space(db, user_id=user_id, space_id=space_id, lock=True)
    context = await collect_preview_context(db, user_id=user_id, space_id=space_id)
    facts = await collect_preview_facts(db, space_id)
    fact_ids = {fact["id"] for fact in facts}
    settings_snapshot = await db.scalar(select(YulloConfig.settings).where(YulloConfig.space_id == space_id))
    chunk_ids = await eligible_preview_chunks(db, space_id=space_id, contents=[
        AppearancePreviewContent(sections=[section]), applied_preview(settings_snapshot or {}),
    ])
    canonical = build_deterministic_landing_content(context.entities)
    canonical_section = next((item for item in canonical.sections if item.type == section.type), None)
    eligible = {
        item.source_entity_id for item in canonical_section.items
        if item.source_entity_id
    } if canonical_section else set()
    if (
        not section.items
        or any(not item_has_eligible_support(item, eligible, fact_ids, chunk_ids) for item in section.items)
    ):
        raise HTTPException(status_code=422, detail="This draft uses details that are no longer public.")

    if section.gallery_video_ids:
        eligible_films = {film.id for film in await gallery_videos(db, space_id)}
        if section.type.value != "portfolio" or any(str(fid) not in eligible_films for fid in section.gallery_video_ids):
            raise HTTPException(status_code=422, detail="Selected portfolio film is unavailable")
    images = await load_appearance_images(db, space_id=space_id, content=AppearancePreviewContent(sections=[section]))
    images.resolve(AppearancePreviewContent(sections=[section]), public=True, strict=True)

    yullo_config = await db.scalar(
        select(YulloConfig)
        .join(Space, Space.id == YulloConfig.space_id)
        .where(
            YulloConfig.space_id == space_id,
            Space.owner_user_id == user_id,
            Space.product == "yullo",
        )
        .with_for_update(of=YulloConfig)
        .execution_options(populate_existing=True)
    )
    if not yullo_config:
        raise HTTPException(status_code=404, detail="Yullo Space configuration not found")
    settings = dict(yullo_config.settings or {})
    applied = dict(settings.get("appearance_applied_sections") or {})
    applied[section.type.value] = section.model_dump(mode="json", by_alias=True)
    settings["appearance_applied_sections"] = applied
    draft = _parse_editor_draft(settings, space_id=space_id)
    if draft:
        draft.preview_content.sections = [item for item in draft.preview_content.sections if item.type != section.type]
        # Retain a pending layout even after its last content section is applied.
        if draft.preview_content.sections or draft.config.presentation_source != PresentationSource.owner:
            settings["appearance_editor_draft"] = draft.model_dump(mode="json", by_alias=True)
        else:
            settings.pop("appearance_editor_draft", None)
    yullo_config.settings = settings
    await finalize_space_mutation(
        db,
        user_id=user_id,
        space_id=space_id,
        public_content_changed=True,
        operation_key=f"appearance.preview.apply:{space_id}:{section.type.value}",
    )
    await db.flush()
    live = canonical
    return images.resolve(merge_applied_sections(
        live, settings, {entity["id"] for entity in context.entities}, fact_ids, chunk_ids
    ))


async def get_live_appearance_preview(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, public: bool = False,
) -> AppearancePreviewContent:
    context = await collect_preview_context(db, user_id=user_id, space_id=space_id)
    config = await db.scalar(select(YulloConfig).where(YulloConfig.space_id == space_id))
    live = build_deterministic_landing_content(context.entities)
    facts = await collect_preview_facts(db, space_id)
    settings = config.settings if config else {}
    content = merge_applied_sections(
        live,
        settings,
        {entity["id"] for entity in context.entities},
        {fact["id"] for fact in facts},
        await eligible_preview_chunks(db, space_id=space_id, contents=[applied_preview(settings)]),
    )
    managed, overridden = await managed_page_records(db, space_id)
    content = filter_extracted_cards(content, managed, overridden)
    return await resolve_preview_images(db, space_id=space_id, content=content, public=public)


async def generate_appearance_preview(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, request: AppearancePreviewRequest,
    supplemental: bool = False,
    displayed_values: list[str] | None = None,
) -> AppearancePreviewResponse:
    """Supply owner-authorized evidence and product policy to shared AI generation."""
    from app.yullo.schemas.appearance_preview import PreviewStatus

    config = get_appearance_runtime_config()
    context = await collect_preview_context(db, user_id=user_id, space_id=space_id)
    facts = await collect_preview_facts(db, space_id)
    if supplemental and displayed_values:
        shown = {value.strip().casefold() for value in displayed_values}
        facts = [fact for fact in facts if fact['value'].strip().casefold() not in shown or fact['note']]
    settings = await db.scalar(select(YulloConfig.settings).where(YulloConfig.space_id == space_id)) or {}
    by_type = {section.type: section for section in build_deterministic_landing_content(context.entities).sections}
    by_type.update({section.type: section for section in applied_preview(settings).sections})
    saved_draft = _parse_editor_draft(settings, space_id=space_id)
    if saved_draft:
        by_type.update({section.type: section for section in saved_draft.preview_content.sections})
    if request.current_content:
        by_type.update({section.type: section for section in request.current_content.sections})
    previous = AppearancePreviewContent(sections=list(by_type.values()))
    visible = {section.type.value for section in request.current_config.sections if section.visible}
    other_sections = AppearancePreviewContent(sections=[
        section for section in previous.sections if section.type.value in visible and section.type != request.section_type
    ])
    other_items = [item for section in other_sections.sections for item in section.items]
    passages = []
    if config.preview_generation_enabled:
        from app.config import settings as app_settings
        from app.orchestra.ai.appearance_preview.category import category_brief
        brief = category_brief(context.space_category, context.space_description, context.space_name)
        topic = request.section_type.value if request.section_type else (brief.topic if brief else ' '.join(sorted(visible)))
        if not brief and not request.section_type:
            from .layouts.payment_card import matches_product
            if matches_product(context.space_name, facts):
                topic = "cashback rewards rates caps exclusions fees conditions and eligibility"
        query = f'{context.space_name} {context.space_category or ""} {topic} {context.space_description or ""}'
        passages = await retrieve_preview_passages(db, space_id=space_id, query=query,
                                                   limit=app_settings.RAG_TOP_K,
                                                   max_characters=config.preview_max_context_characters // 2,
                                                   spread_sources=not request.section_type)
        if (request.section_type == 'portfolio' or (not request.section_type and 'portfolio' in visible)):
            from app.orchestra.ai.appearance_preview.catalog import portfolio_passages, visual_works
            try:
                works = await visual_works(db, space_id)
                if works:
                    catalog = await portfolio_passages(works, space_id, query)
                    # Keep the catalog first when the model context budget trims long retrieved passages.
                    passages = catalog + passages
            except Exception as exc:
                logger.warning('yullo.appearance.catalog_unavailable', extra={'space_id': str(space_id), 'error_type': type(exc).__name__})
    result = await generate_preview(
        context, space_id=space_id, request=request, config=config, facts=facts,
        passages=passages,
        existing_sections=existing_section_context(other_sections, request.section_type) if request.section_type else [],
        policy=dict(
            supplemental=supplemental,
            displayed_values=displayed_values,
            system_prompt=with_guidance(SYSTEM_PROMPT, "appearance", category=context.space_category,
                                        description=context.space_description, name=context.space_name),
            content_model=AppearancePreviewContent,
            response_model=AppearancePreviewResponse, status=PreviewStatus,
            build_content=build_deterministic_landing_content,
            item_supported=item_has_eligible_support,
            require_grounded=True,
            chunk_key=chunk_reference_key,
            item_is_duplicate=lambda item, seen: item_is_duplicate(item, other_items + seen) if request.section_type else False,
        ),
    )
    if result.content:
        images = await load_appearance_images(db, space_id=space_id, content=result.content, suggest=True)
        result.content = images.suggest(result.content, previous)
        logger.info('yullo.appearance.images_suggested', extra={
            'space_id': str(space_id),
            'image_count': sum(bool(item.image_url) for section in result.content.sections for item in section.items),
        })
    return result
