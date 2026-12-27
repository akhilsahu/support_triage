"""Visitor-eligible visual works used before composing an appearance draft."""
import asyncio
import re
from html import unescape
from urllib.parse import urlsplit

from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
from app.orchestra.ai.knowledge.vector_store import get_vector_store
from app.yullo.schemas.appearance_preview import AppearancePreviewContent
from app.orchestra.ai.appearance_preview.images import load_appearance_images, _terms
from app.yullo.services.sources.resources import gallery_videos


def _instagram_post(link):
    parts = link.path.strip('/').split('/')
    return ((link.hostname or '').lower().split('.')[-2:] == ['instagram', 'com']
            and len(parts) in (2, 3) and parts[-2] in {'p', 'reel', 'tv'} and bool(parts[-1]))


async def visual_works(db, space_id):
    images = await load_appearance_images(db, space_id=space_id, content=AppearancePreviewContent(sections=[]))
    films = {film.id: film for film in await gallery_videos(db, space_id)}
    film_links = {film.source_url for film in films.values()}
    works = []
    seen = set()
    for key, source in images.sources.items():
        link = urlsplit(source.source_locator or '')
        host = (link.hostname or '').lower()
        social = host == 'instagram.com' or host.endswith('.instagram.com')
        path = link.path.strip('/').split('/')
        post = _instagram_post(link)
        title = unescape(source.title or '').strip()
        if social and (path[0] in {'accounts', 'challenge'} or title.lower().startswith(('login', 'log in', 'sign up'))):
            continue
        meta = source.source_metadata or {}
        declared = meta.get('assets') or {}
        if post and (not title or title.casefold() in {host, 'instagram.com'}):
            caption = (declared.get('description') or '').partition(': "')[2]
            title = unescape(caption).strip('" ') if caption else ''
        cover = meta.get('preview_image_url') or declared.get('preview_image_url')
        film = films.get(key)
        # An account avatar alone says nothing about a creator's feed.
        candidates = []
        if film or (cover in images.aliases and (not social or post)):
            candidates.append(('film' if film else 'photo', title, cover if cover in images.aliases else None))
        for image in images.source_images.get(key, []):
            label = unescape(image.get('matchText') or '').strip()
            dest = urlsplit(image.get('destinationUrl') or '')
            linked_post = _instagram_post(dest)
            if not label or (social and ('profile picture' in label.lower() or (not post and (image['url'] == cover or not linked_post)))):
                continue
            kind = 'film' if image.get('destinationUrl') in film_links else 'photo'
            candidates.append((kind, label, image['url']))
        for kind, label, url in candidates:
            identifier = url or (film.url if film else None)
            if not identifier or identifier in seen or (not label and not post):
                continue
            seen.add(identifier)
            works.append(dict(kind=kind, title=label[:120], image=url, instagram=social,
                              source=source, doc=active_chunk_doc_id(source)))
    return works


async def portfolio_passages(works, space_id, brief, limit=8):
    """Attach real current chunk references to a bounded, diverse media inventory."""
    terms = _terms(brief)
    ranked = sorted((w for w in works if w['title']), key=lambda work: -len(terms & _terms(work['title'])))
    # Expose different pages before several images from the same page.
    distinct, rest, docs = [], [], set()
    for work in ranked:
        (rest if work['doc'] in docs else distinct).append(work)
        docs.add(work['doc'])
    selected = (distinct + rest)[:limit]
    film = next((w for w in ranked if w['kind'] == 'film'), None)
    if film and film not in selected:
        selected[-1:] = [film]
    passages = []
    store = get_vector_store()
    rows_by_doc = {}
    for work in selected:
        source, doc = work['source'], work['doc']
        if not doc:
            continue
        if doc not in rows_by_doc:
            rows_by_doc[doc] = await asyncio.to_thread(store.get_chunks_by_indices, str(space_id), doc, [0, 1, 2])
        rows = rows_by_doc[doc]
        if not rows:
            continue
        words = _terms(work['title'])
        row = max(rows, key=lambda r: len(words & _terms(r['text'][:800])))
        passages.append({'workType': work['kind'], 'workTitle': work['title'],
                         'content': re.sub(r'https?://[^\s)]+', '', row['text'])[:320], 'isExcerpt': True,
                         'reference': {'sourceItemId': str(source.id), 'sourceVersion': source.source_version or 1,
                                       'chunkId': row['id']}})
    return passages


async def imported_profile_gallery(db, space_id, *, include_websites=False):
    """Bind the first creator portfolio directly to eligible posts and their indexed evidence."""
    from uuid import uuid5
    from app.yullo.schemas.appearance_preview import AppearancePreviewSection
    from app.yullo.services.sources.service import public_source_asset

    images = await load_appearance_images(db, space_id=space_id, content=AppearancePreviewContent(sections=[]))
    films = {film.source_url: film.id for film in await gallery_videos(db, space_id)}
    cards, video_ids, seen = [], [], set()
    for source in images.sources.values():
        meta = source.source_metadata or {}
        if meta.get('provenance') != 'instagram_public_embed' or meta.get('source_version') != source.source_version:
            continue
        doc = active_chunk_doc_id(source)
        if not doc:
            continue
        rows = await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space_id), doc, list(range(20)))
        for image in (meta.get('assets') or {}).get('images') or []:
            if not public_source_asset(image) or image.get('instagram_kind') not in {'p', 'reel'}:
                continue
            post = image.get('destination_url') or ''
            asset = images.aliases.get(image.get('url'))
            if not asset or post in seen:
                continue
            row = next((row for row in rows if post in row['text']), None)
            if not row:
                continue
            seen.add(post)
            caption = image.get('caption') or image['title']
            lead, _, rest = caption.partition('\n')
            if len(lead) > 120:
                lead = lead[:119].rsplit(' ', 1)[0]
                rest = caption[len(lead):].lstrip()
            cards.append(dict(key=f'post:{uuid5(source.id, post)}', title=lead.strip(), description=rest.strip()[:240] or None,
                              meta='Reel' if image['instagram_kind'] == 'reel' else 'Photo',
                              source='grounded', sourceChunks=[dict(sourceItemId=source.id, sourceVersion=source.source_version, chunkId=row['id'])],
                              assetId=asset['id'], imageUrl=asset['preview_url'], automaticImage=True))
            if post in films:
                video_ids.append(films[post])
            if len(cards) == 12:
                break
        if len(cards) == 12:
            break
    if cards:
        return AppearancePreviewSection.model_validate(dict(type='portfolio', heading='Posts and reels', items=cards,
                                                           galleryVideoIds=video_ids))
    if include_websites:
        from .layouts.creator import website_gallery
        return await website_gallery(space_id, images)
