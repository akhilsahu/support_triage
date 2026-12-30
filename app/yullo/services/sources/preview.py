import asyncio
import logging
import re
import uuid
from typing import Any
from urllib.parse import urlparse

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_base import KnowledgeBaseItem
from app.models.space import Space
from app.config import settings
from app.orchestra.ai.ingestion.scraper import smart_scrape_url
from app.yullo.services.sources.stream import source_stream

logger = logging.getLogger(__name__)
events = structlog.get_logger(__name__)

PROMPT_VERSION = "batched-preview-v2"

_DIRECTORY = re.compile(
    r'^(?:explore (?:restaurants?|areas?|by |cities|locations)|popular (?:chains|cities|restaurants)'
    r'|similar restaurants|nearby restaurants|restaurants around|recommended options in)\b', re.I)
_NAV_LINK = re.compile(r'\[[^]\n]{1,100}\]\(https?://[^)\s]+\)')


def _listing_evidence(chunks):
    """Keep the full index. Omit only directory lists from venue fact requests."""
    kept = []
    for chunk in chunks:
        meta = chunk.get('metadata') or {}
        text = str(meta.get('source_text') or chunk.get('document') or '').strip()
        heading, _, body = text.partition('\n')
        section = str(meta.get('section') or '')
        if not (meta.get('is_table') or meta.get('is_table_row')):
            if section == 'Links discovered on this page' and not text.replace('Discovered page link', '').strip():
                continue
            if re.fullmatch(r'(?:Related to .+|Restaurants around .+|Frequent searches.+|Top Stores)', section, re.I) and not re.search(r'[₹$€£%]|\d:\d|booking|hours|phone|address|reservations?', text, re.I):
                continue
        if not (meta.get('is_table') or meta.get('is_table_row')) and (
                _DIRECTORY.match(heading) or _DIRECTORY.match(str(meta.get('section') or ''))):
            content = body if _DIRECTORY.match(heading) else text
            remainder, count = _NAV_LINK.subn('', content)
            # Directory blocks often end in a clipped link or short navigation footer.
            if (count >= 3 and len(remainder.strip()) <= len(content) * .12
                    and not re.search(r'[₹$€£%]|\d:\d|booking|hours|phone|address|reservations?', content, re.I)):
                continue
        kept.append(chunk)
    return kept or chunks


async def extract_and_persist_link_preview(
    db: AsyncSession, *, user_id: uuid.UUID, space_id: uuid.UUID, item_id: uuid.UUID, url: str,
) -> dict[str, Any]:
    from app.orchestra.ai.ingestion.cancellation import run_source_work
    from app.services.ai_usage_context import ai_usage_scope

    source = await db.get(KnowledgeBaseItem, item_id)
    if not source or source.space_id != space_id:
        return {'status': 'unavailable', 'facts': [], 'is_confirmed': False}
    with ai_usage_scope(space_id=space_id, kb_id=source.kb_id, product='yullo', runtime_kind='ingestion'):
        result = await run_source_work(
            lambda: _extract_and_persist_link_preview(
                db, user_id=user_id, space_id=space_id, item_id=item_id, url=url,
            ),
            space_id=space_id, source_id=item_id,
            doc_ids=(f'knowledge:{item_id}:v{source.source_version or 1}',
                     f'preview:{item_id}:v{source.source_version or 1}'),
        )
    return result or {'status': 'cancelled', 'facts': [], 'is_confirmed': False}


async def _extract_and_persist_link_preview(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    space_id: uuid.UUID,
    item_id: uuid.UUID,
    url: str
) -> dict[str, Any]:
    """
    Scrape, index active chunks, then propose facts/entities for review.
    """
    # 1. Enforce Space ownership boundary
    stmt = select(Space).where(Space.id == space_id, Space.owner_user_id == user_id,
                               Space.product == 'yullo')
    owned_space = await db.scalar(stmt)
    if not owned_space:
        logger.warning(f"extract_and_persist_link_preview: Space {space_id} not owned by user {user_id}")
        return {
            "status": "unavailable",
            "title": url,
            "facts": [],
            "target_badges": ["About", "Category", "Aura knowledge"],
            "raw_text": "",
            "is_confirmed": False
        }

    # Fetch KnowledgeBaseItem
    kb_item = await db.get(KnowledgeBaseItem, item_id)
    if not kb_item or kb_item.space_id != space_id:
        logger.warning(f"extract_and_persist_link_preview: KnowledgeBaseItem {item_id} not found in space {space_id}")
        return {
            "status": "unavailable",
            "title": url,
            "facts": [],
            "target_badges": ["About", "Category", "Aura knowledge"],
            "raw_text": "",
            "is_confirmed": False
        }

    preview_version = kb_item.source_version or 1
    space_name = owned_space.display_name or ""
    target_url = url.strip()
    if not target_url.startswith(("http://", "https://")):
        target_url = f"https://{target_url}"

    # 2. Emit progress: Scraping page
    await source_stream.emit_progress(db, space_id=space_id, source_id=item_id, progress=25, stage="Reading website content...")

    # Fetch and clean page content via shared Smart Scraper engine
    from app.yullo.services.sources.dining import listing_media, listing_rows
    from app.yullo.services.sources.providers import zomato

    overview = zomato.zomato_listing_url(target_url)
    scrape = smart_scrape_url(overview or target_url, space_id=space_id, item_id=item_id, include_markup=True, quick_budget=settings.YULLO_QUICK_FETCH_SECONDS)
    extra = None
    if overview:
        scrape_res, extra = await asyncio.gather(scrape, zomato.fetch_media(target_url, preview_version))
        extra = extra or {}
    else:
        scrape_res = await scrape
    markup = scrape_res.raw_bytes
    if not (scrape_res.filename or '').lower().endswith(('.html', '.htm')):
        markup = getattr(scrape_res, 'original_html', b'')
    dining = await listing_media(
        target_url, preview_version, source_html=markup, assets=scrape_res.page_assets,
        text=scrape_res.clean_text, extra=extra,
    )

    from app.yullo.services.sources.events import event_draft, event_fields, event_candidates
    event = None
    if not dining and b'Event' in (markup or b''):
        event = await asyncio.to_thread(event_draft, scrape_res, target_url)
    fields = event_fields(event) if event else {}
    domain = scrape_res.domain or urlparse(target_url).netloc.replace("www.", "") or target_url
    venue = ((dining or {}).get('details') or {}).get('Venue')
    title = scrape_res.title or domain
    if venue and title in (domain, target_url, overview):
        title = venue
    clean_text = scrape_res.clean_text
    page_assets = scrape_res.page_assets
    provenance = scrape_res.provenance
    from app.yullo.services.sources.providers.socials.avatar import capture_avatar
    await capture_avatar(target_url, page_assets)
    profile_page = not dining and (
        owned_space.purpose == 'creator' or provenance == 'instagram_public_embed'
        or re.search(r'\b(creator|portfolio|designer|artist|photographer)\b', title, re.I)
    )
    if dining and dining.get('incompleteMenus'):
        page_assets['incomplete_menus'] = True
    status = "unavailable"

    # Search can start while structured extraction is still running.
    preview_doc_id = f'knowledge:{item_id}:v{preview_version}'
    indexing_status = None
    indexed_count = 0
    prepared = None
    facts: list[dict[str, Any]] = []
    entity_candidates = []
    knowledge = None
    # A validated, same-branch media response can outlive a failed overview request.
    if scrape_res.raw_bytes or (clean_text and len(clean_text) >= 30) or venue:
        from app.orchestra.ai.ingestion import prepare_source
        from app.orchestra.ai.ingestion.indexing import embed_and_store_chunks
        from app.orchestra.ai.knowledge.extraction.source_extraction import (
            extract_chunk_knowledge,
            merge_partial_facts,
        )
        from app.yullo.config.inference import get_source_extraction_options

        async def preview_progress(stage, completed, total):
            await source_stream.emit_progress(
                db, space_id=space_id, source_id=item_id,
                progress=45 + int(40 * completed / max(total, 1)),
                stage=f"Analyzing page content ({completed}/{total})...",
            )

        try:
            events.info('preview.preparation_started', source_id=str(item_id),
                        source_version=preview_version)
            raw = scrape_res.raw_bytes or (clean_text or '').encode('utf-8')
            if profile_page and (scrape_res.filename or '').lower().endswith(('.html', '.htm')):
                from app.yullo.services.sources.providers.socials.profile import prepare_profile_html
                try:
                    raw = await asyncio.to_thread(prepare_profile_html, raw, page_assets)
                except Exception as exc:
                    events.warning('preview.profile_html_unavailable', source_id=str(item_id), error_type=type(exc).__name__)
            if not raw and venue:
                provenance = 'listing_fields'
            if fields or (dining and dining.get('details')):
                # Keep the original for indexing and extraction, adding the same listing's
                # structured record as citable text before recommendations and site navigation.
                details = ('\n'.join(f"{fields['Event']} · {k}: {v}" for k, v in fields.items() if k != 'Event')
                           if fields else '\n'.join(line for _, _, line in listing_rows(dining['details'])))
                if scrape_res.raw_bytes and (scrape_res.filename or '').lower().endswith(('.html', '.htm')):
                    from bs4 import BeautifulSoup
                    dom = BeautifulSoup(raw, 'html.parser')
                    block = dom.new_tag('pre')
                    block.string = details
                    (dom.find('main') or dom.body or dom).insert(0, block)
                    raw = str(dom).encode('utf-8')
                else:
                    raw = details.encode('utf-8') + b'\n\n' + raw
            prepared = await asyncio.to_thread(
                prepare_source, raw,
                scrape_res.filename if scrape_res.raw_bytes else 'content.md',
                web=True,
            )
            clean_text = prepared.document.full_text
            events.info('preview.prepared', source_id=str(item_id),
                        chunks=len(prepared.chunks), pages=prepared.document.page_count)
        except Exception as error:
            indexing_status = 'failed'
            events.warning('preview.preparation_failed', source_id=str(item_id), error_type=type(error).__name__)

        if prepared is not None:
            try:
                await source_stream.emit_progress(
                    db, space_id=space_id, source_id=item_id,
                    progress=40, stage='Preparing source passages...',
                )
                events.info('preview.indexing_started', source_id=str(item_id),
                            doc_id=preview_doc_id, chunks=len(prepared.chunks))
                from app.yullo.services.sources.assets import register_source_assets
                await register_source_assets(
                    db, prepared, user_id=user_id, space_id=space_id, source_id=item_id,
                    source_version=preview_version, source_inventory=page_assets, dining_media=dining,
                )
                # Studio ranks eligible photos on demand after index activation.
                indexed_count = await embed_and_store_chunks(
                    prepared, client_id=str(space_id), session_id=str(uuid.uuid4()),
                    doc_id=preview_doc_id, filename=title, kb_id=str(kb_item.kb_id),
                    space_id=str(space_id), ttl_days=None,
                )
                from app.yullo.services.sources.service import SourceService
                activated = await SourceService().record_source_index(
                    db, user_id=user_id, space_id=space_id, source_id=item_id,
                    source_version=preview_version, doc_id=preview_doc_id,
                    chunk_count=indexed_count, page_count=prepared.document.page_count,
                )
                if not activated:
                    return {'status': 'cancelled', 'facts': [], 'is_confirmed': False}
                indexing_status = 'done'
                events.info('preview.indexed', space_id=str(space_id), source_id=str(item_id),
                            doc_id=preview_doc_id, chunks=indexed_count)
            except Exception as error:
                await db.rollback()
                indexing_status = 'failed'
                events.warning('preview.indexing_failed', source_id=str(item_id), error_type=type(error).__name__)

            # Preserve grounded facts/entities even when an embedding provider fails.
            chunks = [dict(
                document=chunk.text,
                metadata={**chunk.metadata, 'source_text': chunk.source_text or chunk.text,
                          'page': chunk.page, 'section': chunk.section,
                          'doc_id': preview_doc_id,
                          'client_id': str(space_id), 'filename': title,
                          'is_table': chunk.is_table, 'is_table_row': chunk.is_table_row},
            ) for chunk in prepared.chunks]
            if indexing_status == "done":
                # Use persisted chunk IDs for citations. Keep prepared text as a review-only fallback.
                from app.orchestra.ai.knowledge.vector_store import get_vector_store
                try:
                    indexed = await asyncio.to_thread(get_vector_store().get_doc_chunks, str(space_id), preview_doc_id)
                    if indexed:
                        chunks = indexed
                except Exception as exc:
                    logger.warning("preview.chunk_lookup_failed source_id=%s error_type=%s", item_id, type(exc).__name__)
            try:
                evidence = _listing_evidence(chunks) if dining else chunks
                events.info('preview.extraction_scope', source_id=str(item_id), chunks=len(chunks),
                            evidence_chunks=len(evidence))
                options = get_source_extraction_options()
                if fields:
                    from functools import partial
                    options['field_candidates'] = partial(event_candidates, fields)
                    options['line_refs'] = True

                if dining:
                    from functools import partial

                    from app.yullo.services.sources.dining import listing_candidates
                    options['field_candidates'] = partial(listing_candidates, dining.get('details') or {})
                    if venue:
                        options['prompt'] += (
                            '\nVenue listings use “venue · field: value”. For those rows copy the full '
                            'line as evidence_excerpt and the exact venue before · as subject. '
                            'Structured listing fields are already processed. Only add distinct '
                            'facts, with short exact quotes. Keep extracting all supported entities. '
                            'The Space name and section labels are context, never proof. '
                            'Do not repeat the same attribute from navigation or unnamed snippets. '
                            'Keep the terms of offers and prices together.'
                        )
                knowledge = await extract_chunk_knowledge(
                    chunks=evidence, doc_id=preview_doc_id,
                    space_name=space_name, config=options, progress_cb=preview_progress,
                )
                facts = [{**fact, 'text': fact['value'], 'source_locator': target_url}
                         for fact in (knowledge.facts or [])]
                entity_candidates = knowledge.entities or []
            except Exception as error:
                logger.warning('preview.extraction_failed source_id=%s error_type=%s',
                               item_id, type(error).__name__)

    from app.yullo.services.sources.dining import listing_entities
    dashboard_candidates = listing_entities(dining) if indexing_status == 'done' else []
    if indexing_status == 'done' and not dining:
        # Link ingestion may start before the owner selects Creator during onboarding.
        from app.models.yullo_space import YulloSpace
        from app.yullo.services.sources.providers.socials.profile import profile_bookings
        if profile_page or await db.scalar(select(YulloSpace.purpose).where(YulloSpace.space_id == space_id)) == 'creator':
            dashboard_candidates.extend(profile_bookings(page_assets))
    entity_candidates = [*dashboard_candidates, *entity_candidates]

    # Reload under a row lock after model calls. Confirmation or a newer source
    # version must win over a late preview, including its job/publication state.
    kb_item = await db.scalar(select(KnowledgeBaseItem).where(
        KnowledgeBaseItem.id == item_id, KnowledgeBaseItem.space_id == space_id,
    ).with_for_update().execution_options(populate_existing=True))
    if not kb_item:
        return {'status': 'unavailable', 'facts': [], 'is_confirmed': False}
    if (kb_item.source_version or 1) != preview_version:
        return {'status': kb_item.ingestion_status, 'title': kb_item.title,
                'facts': kb_item.extracted_facts or [],
                'is_confirmed': bool((kb_item.source_metadata or {}).get('is_confirmed'))}

    if indexing_status == 'done':
        status = "ready"
    elif facts or entity_candidates or (clean_text and len(clean_text) >= 30):
        status = "ready_to_review"
    elif status != "unavailable":
        status = "insufficient_context"

    target_badges = ["About", "Category", "Aura knowledge"]
    raw_text_snippet = clean_text[:1200] if clean_text else f"Source URL: {target_url}"

    favicon_url = page_assets.get("favicon_url")
    preview_image_url = page_assets.get("preview_image_url")
    logo_url = page_assets.get("logo_url")

    # JSON columns need a new value for SQLAlchemy to persist stage outcomes.
    source_metadata = dict(kb_item.source_metadata or {})
    diagnostics = getattr(knowledge.facts, 'diagnostics', {}) if knowledge else {}
    empty_status = 'candidates_rejected' if diagnostics.get('rejected') else 'no_facts_found'
    source_metadata.update({
        "status": status,
        "prompt_version": PROMPT_VERSION,
        "source_version": preview_version,
        "raw_text": raw_text_snippet,
        "target_badges": target_badges,
        "is_confirmed": source_metadata.get('chunks_enabled', True),
        "indexing_status": indexing_status,
        "provenance": provenance,
        "favicon_url": favicon_url,
        "preview_image_url": preview_image_url,
        "logo_url": logo_url,
        "assets": page_assets,
        "raw_html_path": page_assets.get("raw_html_path"),
        "raw_deep_path": page_assets.get("raw_deep_path"),
        "fact_extraction_status": (
            knowledge.fact_error or ('done' if facts else empty_status)
            if knowledge else 'failed' if clean_text else None
        ),
        "entity_extraction_status": (
            knowledge.entity_error or ('done' if entity_candidates else 'no_entities_found')
            if knowledge else 'failed' if clean_text else None
        ),
    })

    # Keep an owner-supplied label. When the initial title is only the URL,
    # replace it with the scraped page title for a friendlier source list.
    persisted_title = (
        kb_item.title
        if kb_item.title and kb_item.title != target_url
        else (title or domain)
    )
    kb_item.title = persisted_title
    saved_facts = facts
    if knowledge is not None and knowledge.facts is not None:
        if knowledge.fact_error == 'partial':
            saved_facts = merge_partial_facts(kb_item.extracted_facts, facts, preview_doc_id)
        kb_item.extracted_facts = saved_facts
        source_metadata['fact_extraction_diagnostics'] = getattr(knowledge.facts, 'diagnostics', {})
    kb_item.source_metadata = source_metadata
    kb_item.ingestion_status = status

    # Preserve manual decisions when a preview is retried.
    db.add(kb_item)

    if facts:
        from sqlalchemy import select as sa_select

        from app.models.kb_fact import KBFact

        # Check existing facts for this source item to avoid inserting duplicates on re-preview
        existing_facts = (
            await db.scalars(
                sa_select(KBFact).where(
                    KBFact.source_item_id == kb_item.id,
                    KBFact.space_id == space_id,
                    KBFact.source_version == preview_version,
                )
            )
        ).all()
        existing_values = {(ef.subject.strip().casefold(), ef.label.strip().casefold(),
                            ef.value.strip().casefold()) for ef in existing_facts if ef.value}

        from app.yullo.services.sources.fact_review import default_fact_key, supported_defaults
        defaults = await supported_defaults(db, kb_item, facts) if indexing_status == "done" else set()
        for f in facts:
            val = (f.get("text") or "").strip()
            identity = (f['subject'].casefold(), f['label'].casefold(), val.casefold())
            if val and identity not in existing_values:
                automatic = default_fact_key(f) in defaults
                kbf = KBFact(
                    kb_id=kb_item.kb_id,
                    space_id=kb_item.space_id,
                    subject=f["subject"],
                    label=f["label"],
                    value=val,
                    note=(f.get("note" if automatic else "evidence_excerpt") or "").strip(),
                    review_status="source_authoritative" if automatic else "extracted",
                    verified=automatic,
                    maintenance_mode="auto_from_source" if automatic else None,
                    source_doc_id=f.get("source_doc_id"),
                    source_chunk_id=f.get("source_chunk_id") or None,
                    source_page=f.get("source_page"),
                    source_item_id=kb_item.id,
                    source_filename=persisted_title,
                    source_version=preview_version,
                )
                db.add(kbf)
                existing_values.add(identity)

    # Persist extracted structured entity candidates into YulloSpaceEntity & YulloSpaceEntityEvidence
    if entity_candidates:
        from app.yullo.services.entities.extraction import persist_entity_candidates
        await persist_entity_candidates(
            db,
            source_item_id=kb_item.id,
            source_version=kb_item.source_version or 1,
            candidates=entity_candidates, authoritative_listing=dashboard_candidates,
            reconcile=bool(knowledge and not knowledge.entity_error),
        )

    await db.commit()

    # Streaming only announces already-persisted candidates; it cannot approve them.
    if facts:
        await source_stream.emit_facts_streamed(
            db, space_id=space_id, source_id=item_id, facts=saved_facts,
            progress=90, stage='Page facts processed',
        )

    # Emit final completion through stream broadcaster
    await source_stream.emit_completed(
        db,
        space_id=space_id,
        source_id=item_id,
        source_version=preview_version,
        facts=saved_facts if knowledge is not None and knowledge.facts is not None else None,
        assets=page_assets,
        status=status,
    )

    return {
        "status": status,
        "title": persisted_title,
        "facts": saved_facts,
        "target_badges": target_badges,
        "raw_text": raw_text_snippet,
        "is_confirmed": source_metadata.get('chunks_enabled', True),
        "prompt_version": PROMPT_VERSION,
        "source_version": preview_version,
        "favicon_url": favicon_url,
        "preview_image_url": preview_image_url,
        "logo_url": logo_url,
        "assets": page_assets,
    }
