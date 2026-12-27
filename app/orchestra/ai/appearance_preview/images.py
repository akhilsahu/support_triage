"""Resolve and suggest existing images using current Space disclosure policy."""
from __future__ import annotations

import asyncio
import logging
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import select

from app.models.kb_fact import KBFact
from app.models.space import Space
from app.models.yullo_space_entity import YulloSpaceEntityEvidence
from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
from app.orchestra.ai.knowledge.retrieval.images_retrieval import query_terms, safe_image_url, select_chat_images
from app.orchestra.ai.appearance_preview.asset_persistence import list_source_extracted_assets
from app.yullo.config.inference import get_chat_image_config
from app.yullo.models.appearance_asset import YulloAppearanceAsset
from app.yullo.schemas.appearance_preview import AppearancePreviewContent, AppearancePreviewSection
from app.yullo.services.entities.payloads import project_public_entity_payload
from app.yullo.services.entities.service import get_public_entities
from app.orchestra.ai.appearance_preview.evidence import chunk_reference_key
from app.yullo.schemas.retrieval import YulloExecutionContext

logger = logging.getLogger(__name__)


def _reference(item):
    if not item.source_entity_id and not item.source_fact_ids:
        return 'chunks', tuple(sorted(chunk_reference_key(ref) for ref in item.source_chunks))
    return ('entity', item.source_entity_id) if item.source_entity_id else (
        'facts', tuple(sorted(str(value) for value in item.source_fact_ids)),
    )


_MEDIA_STOP = set("the and from this that with are was were has have for via about into its how our your one over through used image images photo photos preview pictures picture photographs photography video film source website page official featured selected introduction overview description work works cover file jpg jpeg png webp svg www https com org".split())


def _terms(text):
    clean = unquote(text or '').replace('_', ' ')
    words = query_terms(clean) - _MEDIA_STOP
    words.update(word for word in re.findall(r'[^\W_]+', clean.casefold())
                 if any(c.isdigit() for c in word) and any(c.isalpha() for c in word))
    return {word[:-1] if len(word) > 4 and word.endswith("s") else word for word in words}


def _media_label(url):
    return re.sub(r"\.[a-zA-Z0-9]+$", "", urlsplit(url).path.rsplit("/", 1)[-1])


@dataclass
class AppearanceImages:
    assets: dict
    aliases: dict
    media: dict
    sources: dict
    source_images: dict
    references: dict
    chunks: dict
    films: list = field(default_factory=list)
    labels: dict = field(default_factory=dict)

    def resolve(self, content, *, public=False, strict=False):
        """Resolve URLs from eligible IDs; supplied URLs never establish permission."""
        for section in content.sections:
            for item in section.items:
                if not item.asset_id and not item.image_url:
                    continue
                asset = self.assets.get(item.asset_id) if item.asset_id else self.aliases.get(item.image_url)
                if not asset:
                    if strict:
                        raise HTTPException(422, 'This image is no longer available. Choose another image.')
                    item.image_url, item.asset_id = '', None
                    continue
                item.asset_id = asset['id']
                item.image_url = asset['url'] if public else asset['preview_url']
        return content

    def public_reels(self, content):
        """Match public post destinations to the original published covers, never raw video files."""
        from app.yullo.services.sources.service import public_source_asset

        links = {}
        for section in content.sections:
            if section.type.value != "portfolio":
                continue
            for item in section.items:
                if not item.key.startswith("post:") or not item.image_url or item.source != "grounded":
                    continue
                for ref in item.source_chunks:
                    source = self.sources.get(str(ref.source_item_id))
                    if not source or source.source_version != ref.source_version:
                        continue
                    meta = source.source_metadata or {}
                    if (not public_source_asset(meta) or meta.get("provenance") != "instagram_public_embed"
                            or meta.get("source_version") != ref.source_version):
                        continue
                    for image in (meta.get("assets") or {}).get("images") or []:
                        if not public_source_asset(image) or image.get("instagram_kind") != "reel":
                            continue
                        post = image.get("destination_url")
                        if (image.get("url") == item.image_url and isinstance(post, str)
                                and re.fullmatch(r"https://www\.instagram\.com/reel/[\w-]+/", post, re.ASCII)
                                and item.key == f"post:{uuid5(source.id, post)}"):
                            links[item.key] = post
        return links

    def suggest(self, content, previous=None):
        previous_items = defaultdict(list)
        for section in previous.sections if previous else []:
            for item in section.items:
                previous_items[(section.type, _reference(item))].append(item)
        counts = Counter((section.type, _reference(item)) for section in content.sections for item in section.items)
        candidates = dict(self.labels)
        source_for = defaultdict(set)
        for source_id, source in self.sources.items():
            meta = source.source_metadata or {}
            cover = meta.get('preview_image_url')
            if cover in self.aliases:
                candidates[cover] = ' '.join([candidates.get(cover, ''), source.title or '', _media_label(source.source_locator or ''), meta.get('description') or ''])
                source_for[cover].add(source_id)
            for image in self.source_images[source_id]:
                url = image['url']
                candidates[url] = ' '.join([candidates.get(url, ''), image.get('matchText') or '', _media_label(url)])
                source_for[url].add(source_id)
        labels = {url: _terms(label) for url, label in candidates.items() if url in self.aliases}
        frequencies = Counter(term for words in labels.values() for term in words)
        weights = {term: 1 + math.log((len(labels) + 1) / (count + 1)) for term, count in frequencies.items()}
        image_config = get_chat_image_config()
        for section in content.sections:
            used_urls = set()
            film_scores = {}
            if section.type.value == 'portfolio':
                section.gallery_video_ids = []
            for item in section.items:
                # Image fields from text generation are proposals, never trusted URLs.
                item.image_url, item.asset_id, item.automatic_image = None, None, True
                key = (section.type, _reference(item))
                refs = [('entity', item.source_entity_id)] if item.source_entity_id else []
                refs.extend(('fact', str(value)) for value in item.source_fact_ids)
                refs.extend(('chunk', value.chunk_id) for value in item.source_chunks)
                support = {sid for ref in refs for sid, _ in self.references.get(ref, [])}
                title_terms = _terms(item.title)
                terms = title_terms | _terms(item.description)
                identifiers = {term for term in title_terms if any(c.isdigit() for c in term)}
                def relevance(words):
                    return sum(weights.get(term, 1) * (2 if term in title_terms else 1)
                               for term in terms.intersection(words))
                if section.type.value == 'portfolio':
                    film_matches = []
                    for film in self.films:
                        words = _terms(film.title + ' ' + _media_label(film.url)) | labels.get(film.poster, set())
                        score = relevance(words)
                        overlap = terms & words
                        cited = film.id in support
                        if identifiers.issubset(words) and ((title_terms & words and len(overlap) >= 2) or (cited and overlap)):
                            film_matches.append((score + 4 * cited, film.id))
                    if film_matches:
                        score, fid = max(film_matches)
                        film_scores[fid] = max(film_scores.get(fid, 0), score)
                matches = previous_items[key]
                if len(matches) != 1 or counts[key] != 1:
                    matches = [old for old in matches if old.title.casefold() == item.title.casefold()]
                if len(matches) == 1 and not matches[0].automatic_image and (matches[0].image_url is not None or matches[0].asset_id):
                    # Empty imageUrl is the existing explicit Remove marker.
                    old = matches[0]
                    asset = self.assets.get(old.asset_id) if old.asset_id else self.aliases.get(old.image_url)
                    if old.image_url == '' or asset:
                        item.image_url, item.asset_id, item.automatic_image = old.image_url, old.asset_id, False
                        if asset:
                            used_urls.add(asset['url'])
                        continue
                urls = self.media.get(item.source_entity_id, [])
                if not urls:
                    source_ids, passages = set(), []
                    for ref in refs:
                        for source_id, chunk_id in self.references.get(ref, []):
                            source = self.sources[source_id]
                            source_ids.add(source_id)
                            passages.append({
                                'content': item.title + ' ' + (item.description or ''),
                                'meta': {**self.chunks.get(chunk_id, {}), 'doc_id': active_chunk_doc_id(source)},
                            })
                    images = select_chat_images(
                        [self.sources[source_id] for source_id in sorted(source_ids)], passages,
                        item.title + ' ' + (item.description or ''), config=image_config,
                        images_for_source=lambda source: self.source_images[str(source.id)],
                        doc_id_for_source=active_chunk_doc_id,
                    )
                    linked = {image['url'] for image in images}
                    ranked = []
                    for url, words in labels.items():
                        score = relevance(words)
                        same_source = bool(support & source_for[url])
                        # Avoid matching an unrelated navigation thumbnail solely by page membership.
                        title_hits = title_terms & words
                        if title_hits and identifiers.issubset(words) and (score >= 4 or same_source or url in linked):
                            ranked.append((score + 2 * same_source + 3 * (url in linked), url))
                    urls = [url for _, url in sorted(ranked, key=lambda row: (-row[0], row[1]))]
                eligible = [self.aliases[url] for url in urls if url in self.aliases]
                asset = next((candidate for candidate in eligible if candidate['url'] not in used_urls), None)
                if asset:
                    item.asset_id, item.image_url = asset['id'], asset['preview_url']
                    used_urls.add(asset['url'])
            if section.type.value == 'portfolio':
                section.gallery_video_ids = [UUID(fid) for fid in sorted(film_scores, key=film_scores.get, reverse=True)[:len(section.items)]]
        return self.resolve(content)


async def load_appearance_images(db, *, space_id: UUID, content: AppearancePreviewContent, suggest=False) -> AppearanceImages:
    """Caller authorizes the Space; every image is rechecked against current public inputs."""
    from app.yullo.services.sources.service import source_images, load_chat_sources
    from app.yullo.services.sources.assets import hydrate_passage_assets

    assets, aliases, media = {}, {}, {}

    def register(url, *, asset_id=None, preview_url=None):
        identifier = str(asset_id or uuid5(NAMESPACE_URL, url))
        asset = {'id': identifier, 'url': url, 'preview_url': preview_url or url}
        assets[identifier] = asset
        aliases[url] = aliases[asset['preview_url']] = asset

    uploads = (await db.scalars(select(YulloAppearanceAsset).join(
        Space, Space.id == YulloAppearanceAsset.space_id,
    ).where(YulloAppearanceAsset.space_id == space_id, YulloAppearanceAsset.status == 'active', Space.product == 'yullo'))).all()
    labels = {}
    for asset in uploads:
        register(f'/api/v1/yullo/public/assets/{asset.id}', asset_id=asset.id,
                 preview_url=f'/api/v1/yullo/spaces/{space_id}/appearance/assets/{asset.id}/content')
        labels[f'/api/v1/yullo/public/assets/{asset.id}'] = f'{asset.alt_text or ""} {_media_label(asset.filename)}'
    for entity in await get_public_entities(db, space_id):
        payload = project_public_entity_payload(entity)
        urls = payload.get('media_urls') or []
        urls = urls if isinstance(urls, list) else []
        urls = [*urls, payload.get('image_url')]
        media[str(entity.id)] = [url for value in urls if (url := safe_image_url(value))]
        for url in media[str(entity.id)]:
            register(url)

    _, sources_by_doc = await load_chat_sources(db, YulloExecutionContext(space_id=space_id, kb_ids=[]), refresh=True)
    sources = {str(source.id): source for source in sources_by_doc.values()}
    images = {key: source_images(source) for key, source in sources.items()}
    for asset in await list_source_extracted_assets(db, space_id=space_id, source_items=list(sources.values()), public_only=True):
        if safe_image_url(asset.url):
            register(asset.url)
    images = {key: [image for image in values if image.get('url') in aliases]
              for key, values in images.items()}
    if not suggest:
        return AppearanceImages(assets, aliases, media, sources, images, {}, {})

    entity_ids = {UUID(item.source_entity_id) for section in content.sections for item in section.items if item.source_entity_id in media}
    fact_ids = {value for section in content.sections for item in section.items for value in item.source_fact_ids}
    references = defaultdict(list)

    def reference(kind, identifier, source_id, version, chunk_id):
        source_id = str(source_id)
        source = sources.get(source_id)
        if source and (version is None or version == (source.source_version or 1)):
            references[(kind, str(identifier))].append((source_id, chunk_id))

    if entity_ids:
        rows = (await db.scalars(select(YulloSpaceEntityEvidence).where(
            YulloSpaceEntityEvidence.space_id == space_id, YulloSpaceEntityEvidence.entity_id.in_(entity_ids),
        ))).all()
        for row in rows:
            reference('entity', row.entity_id, row.source_item_id, row.source_version,
                      (row.locator_metadata or {}).get('source_chunk_id'))
    if fact_ids:
        rows = (await db.scalars(select(KBFact).where(KBFact.space_id == space_id, KBFact.id.in_(fact_ids)))).all()
        for row in rows:
            reference('fact', row.id, row.source_item_id, row.source_version, row.source_chunk_id)

    for section in content.sections:
        for item in section.items:
            for ref in item.source_chunks:
                reference('chunk', ref.chunk_id, ref.source_item_id, ref.source_version, ref.chunk_id)

    indices = defaultdict(set)
    for values in references.values():
        for source_id, chunk_id in values:
            doc_id = active_chunk_doc_id(sources[source_id])
            prefix = f'{space_id}:{doc_id}:'
            if isinstance(chunk_id, str) and chunk_id.startswith(prefix) and chunk_id[len(prefix):].isdigit():
                indices[doc_id].add(int(chunk_id[len(prefix):]))
    chunks = {}
    if indices:
        try:
            from app.orchestra.ai.knowledge.vector_store import get_vector_store
            store = get_vector_store()
            for doc_id, values in indices.items():
                ordered = sorted(values)
                for start in range(0, len(ordered), 20):
                    rows = await asyncio.to_thread(store.get_chunks_by_indices, str(space_id), doc_id,
                                                   ordered[start:start + 20], content=False)
                    passages = [{'content': '', 'meta': row['metadata']} for row in rows]
                    hydrate_passage_assets(sources_by_doc, passages)
                    for row, passage in zip(rows, passages):
                        chunks[row['id']] = passage['meta']
        except Exception as error:
            logger.warning('yullo.appearance.image_metadata_unavailable', extra={'space_id': str(space_id), 'error_type': type(error).__name__})
    from app.yullo.services.sources.resources import gallery_videos
    films = await gallery_videos(db, space_id)
    return AppearanceImages(assets, aliases, media, sources, images, references, chunks, films, labels)


def applied_preview(settings: dict) -> AppearancePreviewContent:
    sections = {}
    for key, raw in (settings.get('appearance_applied_sections') or {}).items():
        try:
            section = AppearancePreviewSection.model_validate(raw)
            if section.type.value == key:
                sections[key] = section
        except ValueError:
            continue
    return AppearancePreviewContent(sections=list(sections.values()))


async def resolve_preview_images(db, *, space_id, content, public=False):
    if not any(item.image_url or item.asset_id for section in content.sections for item in section.items):
        return content
    images = await load_appearance_images(db, space_id=space_id, content=content)
    return images.resolve(content, public=public)


async def use_source_cover(db, *, user_id, space_id, source, replacing_asset=None):
    """Derive the opening image from an explicitly linked, owner-selected file."""
    import io
    import fitz
    from pathlib import Path
    from fastapi import UploadFile
    from app.orchestra.ai.appearance_preview.asset_persistence import upload_asset
    from app.orchestra.ai.ingestion.storage import materialize
    from app.orchestra.ai.appearance_preview.persistence import get_appearance, update_appearance
    from app.yullo.schemas.appearance import AppearanceUpdateRequest

    state = await get_appearance(db, user_id=user_id, space_id=space_id)
    config = state.published_config
    if replacing_asset and str(config.hero.asset_id) != replacing_asset:
        return  # The owner chose different artwork after linking this file.
    if source.space_id != space_id or source.item_type != 'document':
        raise HTTPException(422, 'Choose an uploaded PDF or image')
    metadata = source.source_metadata or {}
    if metadata.get('visibility', 'public') != 'public' or metadata.get('disclosure_mode', 'direct') != 'direct':
        raise HTTPException(422, 'This source cannot be displayed as a public image')
    title = Path(source.title or '').name
    async with materialize(source.source_locator) as path:
        if title.lower().endswith('.pdf'):
            def first_page():
                with fitz.open(path) as doc:
                    page = doc[0]
                    scale = min(2, 1600 / max(page.rect.width, page.rect.height))
                    return page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes('png')
            try:
                body = await asyncio.to_thread(first_page)
            except (ValueError, RuntimeError, IndexError, ZeroDivisionError) as exc:
                raise HTTPException(422, 'Could not render the first page') from exc
            title = Path(title).stem + '.png'
        else:
            body = await asyncio.to_thread(path.read_bytes)
    asset = await upload_asset(db, user_id=user_id, space_id=space_id,
                               upload=UploadFile(filename=title, file=io.BytesIO(body)))
    config = config.model_copy(update={'hero': config.hero.model_copy(update={'asset_id': asset.id, 'visible': True})})
    await update_appearance(db, user_id=user_id, space_id=space_id,
                            request=AppearanceUpdateRequest(config=config, expectedRevision=state.revision))
    source.source_metadata = {**(source.source_metadata or {}), 'appearance_cover_id': str(asset.id)}
