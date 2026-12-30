from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.kb_fact import KBFact
from app.models.knowledge_base import KnowledgeBaseItem
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.schemas.knowledge import SourceFactResponse


def _normalized(value):
    return " ".join(str(value or "").casefold().split())


# Only additive attributes may have multiple defaults. Prices, dates, and
# other single-valued fields still use the conflict checks below.
_LIST_LABELS = frozenset({
    'highlights', 'event highlights', 'lineup', 'amenities', 'facilities',
    'cuisines', 'features', 'inclusions', 'languages', 'services', 'activities',
    'skills', 'specialties', 'topics', 'benefits',
})


def _listed_in_chunk(text, key):
    subject, label, value = key
    lines = [_normalized(line) for line in text.splitlines() if line.strip()]
    if not lines or lines[0] not in {subject, f'name: {subject}', f'# {subject}'}:
        return False
    for i, line in enumerate(lines):
        if line.strip('# ').rstrip(':') != label:
            continue
        for entry in lines[i + 1:]:
            if (len(entry) > 125 or ':' in entry or entry.startswith('#')
                    or entry.rstrip(':') in _LIST_LABELS or entry in {'read more', 'book now', 'terms and conditions'}):
                break
            if entry.lstrip('•- *').strip() == value:
                return True
        break
    return False


async def _list_passages(item, doc, facts):
    from app.orchestra.ai.knowledge.extraction.facts.extractor import _source_text
    from app.orchestra.ai.knowledge.vector_store import get_vector_store

    ids = {f.get('source_chunk_id') for f in facts if f.get('source_doc_id') == doc
           and _normalized(f.get('label')) in _LIST_LABELS and f.get('source_chunk_id')}
    if not ids:
        return {}
    try:
        chunks = await asyncio.to_thread(get_vector_store().get_doc_chunks, str(item.space_id), doc)
        return {c['id']: _source_text(c) for c in chunks if c.get('id') in ids
                and not (c.get('metadata') or {}).get('is_table_row')}
    except Exception as exc:
        import structlog
        structlog.get_logger(__name__).warning('knowledge.list_evidence_unavailable',
                                              source_id=str(item.id), error_type=type(exc).__name__)
        return {}


async def supported_defaults(db, item, facts):
    """Return evidence-backed, unambiguous keys. The source must already be active."""
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
    from app.yullo.services.sources.service import public_source_asset

    meta = item.source_metadata or {}
    doc = active_chunk_doc_id(item)
    if not facts or not doc or not public_source_asset(meta) or meta.get("chunks_enabled") is not True:
        return set()

    def exact(text, fragment):
        return re.search(r"(?<!\w)" + re.escape(fragment) + r"(?!\w)", text) is not None

    passages = await _list_passages(item, doc, facts)
    listed = set()
    values = {}
    eligible = set()
    for fact in facts:
        key = default_fact_key(fact)
        subject, label, value = key
        values.setdefault(key[:2], set()).add(value)
        excerpt = _normalized(fact.get("evidence_excerpt"))
        if (all(key) and fact.get("source_chunk_id") and fact.get("source_doc_id") == doc
                and exact(excerpt, value)
                and not re.search(r"\b(?:password|pin|otp|ifsc|bank account|api key|secret|passcode)\b", excerpt + " " + label + " " + subject)):
            if exact(excerpt, subject):
                eligible.add(key)
            passage = passages.get(fact['source_chunk_id'])
            if (passage and label in _LIST_LABELS and not fact.get('note')
                    and _listed_in_chunk(passage, key)):
                listed.add(key)
                eligible.add(key)
    # Check other values and previous owner decisions before enabling a candidate.
    rows = await db.execute(select(KBFact.subject, KBFact.label, KBFact.value,
                                   KBFact.source_item_id, KBFact.review_status, KBFact.maintenance_mode).where(
        KBFact.space_id == item.space_id, KBFact.superseded_by_id.is_(None),
        or_(KBFact.verified.is_(True), KBFact.source_item_id == item.id),
    ))
    blocked = set()
    for subject, label, value, source, status, mode in rows:
        pair = (_normalized(subject), _normalized(label))
        if source == item.id and (status == "rejected" or mode == "owner_override"):
            blocked.add((*pair, _normalized(value)))
        if status in ("owner_confirmed", "source_authoritative"):
            values.setdefault(pair, set()).add(_normalized(value))
    for excluded in meta.get("excluded_fact_keys") or []:
        blocked.add(tuple(map(_normalized, excluded)))
    return {key for key in eligible - blocked if key in listed or len(values[key[:2]]) == 1}


def default_fact_key(fact):
    return tuple(_normalized(fact.get(k)) for k in ("subject", "label", "value"))


async def _require_owned_source(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, source_id: UUID
) -> tuple[YulloSpace, KnowledgeBaseItem]:
    statement = (
        select(YulloSpace, KnowledgeBaseItem)
        .join(Space, Space.id == YulloSpace.space_id)
        .join(KnowledgeBaseItem, KnowledgeBaseItem.space_id == Space.id)
        .where(
            Space.id == space_id,
            Space.owner_user_id == user_id,
            Space.product == "yullo",
            KnowledgeBaseItem.id == source_id,
        )
    )
    row = (await db.execute(statement)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return row[0], row[1]


def _source_locator(fact: KBFact, source: KnowledgeBaseItem) -> str:
    if fact.source_page:
        return f"Page {fact.source_page}"
    if fact.source_chunk_id:
        return f"Chunk {fact.source_chunk_id}"
    return source.source_locator or source.title or "Source excerpt"


def _to_response(fact: KBFact, source: KnowledgeBaseItem) -> SourceFactResponse:
    return SourceFactResponse(
        id=fact.id,
        source_item_id=source.id,
        source_version=fact.source_version,
        subject=fact.subject,
        label=fact.label,
        value=fact.value,
        note=fact.note,
        review_status=fact.review_status,
        verified=fact.verified,
        automatically_used=fact.maintenance_mode in {"auto_from_source", "indexed_amount"},
        source_page=fact.source_page,
        source_chunk_id=str(fact.source_chunk_id) if fact.source_chunk_id else None,
        source_locator=_source_locator(fact, source),
        last_verified_at=fact.last_verified_at,
    )


def apply_fact_review(fact: KBFact, *, review_status: str, reviewed_at: datetime) -> bool:
    if review_status not in {"owner_confirmed", "rejected", "extracted"}:
        raise ValueError("Unsupported fact review status")
    if fact.review_status == "superseded" or (fact.review_status == "source_authoritative" and fact.maintenance_mode not in {"auto_from_source", "indexed_amount"}):
        raise ValueError(f"A {fact.review_status} fact cannot be changed here")

    verified = review_status == "owner_confirmed"
    changed = fact.review_status != review_status or fact.verified != verified
    if not changed:
        return False

    if fact.maintenance_mode in {"auto_from_source", "indexed_amount"}:
        fact.maintenance_mode = "owner_override"
    fact.review_status = review_status
    fact.verified = verified
    fact.last_verified_at = reviewed_at if verified else None
    return True


async def list_source_facts(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, source_id: UUID
) -> list[SourceFactResponse]:
    _, source = await _require_owned_source(
        db, user_id=user_id, space_id=space_id, source_id=source_id
    )
    conditions = [
        KBFact.space_id == space_id,
        KBFact.kb_id == source.kb_id,
        KBFact.source_item_id == source.id,
        KBFact.superseded_by_id.is_(None),
    ]
    if source.source_version is not None:
        conditions.append(
            or_(
                KBFact.source_version.is_(None),
                KBFact.source_version == source.source_version,
            )
        )
    facts = (
        await db.scalars(
            select(KBFact)
            .where(*conditions)
            .order_by(KBFact.source_page.asc().nullslast(), KBFact.created_at.asc())
        )
    ).all()
    if facts:
        return [_to_response(fact, source) for fact in facts]

    # Fallback to source.extracted_facts if KBFact table has no persisted rows yet
    if source.extracted_facts:
        fallback_facts: list[SourceFactResponse] = []
        for i, ef in enumerate(source.extracted_facts):
            val = ef.get("value") or ef.get("text") or ""
            if val:
                fallback_facts.append(SourceFactResponse(
                    id=UUID(int=source.id.int ^ (i + 1)),
                    source_item_id=source.id,
                    source_version=source.source_version,
                    subject=ef.get("subject") or source.title or "Fact",
                    label=ef.get("label") or "Overview",
                    value=val,
                    note=ef.get("note") or ef.get("evidence_excerpt"),
                    review_status="extracted",
                    verified=False,
                    source_locator=ef.get("source_locator") or source.source_locator or "Web Page",
                ))
        return fallback_facts

    return []


async def review_source_fact(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    source_id: UUID,
    fact_id: UUID,
    review_status: str,
    expected_status: str | None,
) -> SourceFactResponse:
    yullo_space, source = await _require_owned_source(
        db, user_id=user_id, space_id=space_id, source_id=source_id
    )
    fact = await db.scalar(
        select(KBFact)
        .where(
            KBFact.id == fact_id,
            KBFact.space_id == space_id,
            KBFact.kb_id == source.kb_id,
            KBFact.source_item_id == source.id,
        )
        .with_for_update()
    )
    if fact is None:
        raise HTTPException(status_code=404, detail="Fact not found")
    if (
        source.source_version is not None
        and fact.source_version is not None
        and fact.source_version != source.source_version
    ):
        raise HTTPException(status_code=409, detail="Fact belongs to an older source version")
    if expected_status is not None and fact.review_status != expected_status:
        raise HTTPException(status_code=409, detail="Fact status changed; refresh and try again")

    try:
        changed = apply_fact_review(
            fact,
            review_status=review_status,
            reviewed_at=datetime.now(UTC),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if changed:
        yullo_space.context_version = (yullo_space.context_version or 0) + 1
        await db.flush()
    return _to_response(fact, source)
