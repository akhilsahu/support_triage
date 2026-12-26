"""Import ordered restaurant media without indexing scripts or reviewer profiles."""
import asyncio
import json
import re
from urllib.parse import urlsplit

import httpx
import structlog

from app.config import settings

log = structlog.get_logger(__name__)
_LISTING = re.compile(
    r'(https://(?:www\.)?zomato\.com/[a-z0-9-]+/[a-z0-9-]+)'
    r'(?:/(?:info|menu|photos|reviews|book|order|overview))?/?', re.I
)


def zomato_listing_url(url: str) -> str | None:
    """Find the restaurant overview for supported public listing tabs."""
    match = _LISTING.fullmatch(re.split(r'[?#]', url, maxsplit=1)[0])
    return match[1] if match else None

_IMAGE = re.compile(r'https://[a-z0-9-]+\.zmtcdn\.com/data/(?:dining_catalog|menus|pictures)/[\w/-]+\.(?:jpg|jpeg|webp|png)', re.I)


def parse_media(html, path):
    marker = re.search(r'window\.__PRELOADED_STATE__\s*=\s*JSON\.parse\(', html)
    if not marker:
        return {}
    state = json.loads(json.JSONDecoder().raw_decode(html, marker.end())[0])
    current = state['pages']['current']
    if current['name'] != 'restaurant' or urlsplit(current['pageUrl']).path.rstrip('/') != path:
        return {}
    rid = str(current['resId'])
    sections = state['pages']['restaurant'][rid]['sections']
    result = {}
    for group in sections.get('SECTION_IMAGE_MENU', {}).get('menuItems', [])[:15]:
        label = group['label'].strip().lower()
        urls = [page['url'].split('?')[0] for page in group['pages']]
        if (re.fullmatch(r'[\w -]{1,40}', label) and 0 < len(urls) <= 150
                and all(_IMAGE.fullmatch(url) for url in urls)):
            result[label] = urls
    photos = []
    for entity in sections.get('SECTION_GALLERY_PHOTOS', {}).get('entities', []):
        for key in entity.get('entity_ids', []):
            url = state['entities']['IMAGES'][key]['url'].split('?')[0]
            if _IMAGE.fullmatch(url) and f'/{rid}/' in url and url not in photos:
                photos.append(url)
    return {'menus': result, 'photos': photos[:16], 'restaurant': rid}


async def listing_media(url, version, *, source_html=None):
    from . import swiggy
    swiggy_id = swiggy.listing_id(url)
    if swiggy_id:
        try:
            if source_html is None:
                from app.orchestra.ai.ingestion.scraper.registry import fetch_url
                source_html = (await fetch_url(url, mode='quick')).raw
            result = await asyncio.to_thread(swiggy.read_listing, source_html, url)
            return {'version': version, **result} if any(result.values()) else None
        except Exception as exc:
            log.warning('listing.swiggy_unavailable', error_type=type(exc).__name__)
            return None
    base = zomato_listing_url(url)
    if not base or not settings.FIRECRAWL_API_KEY:
        return None

    async def fetch(part):
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(settings.FIRECRAWL_BASE_URL.rstrip('/') + '/v2/scrape',
                    headers={'Authorization': 'Bearer ' + settings.FIRECRAWL_API_KEY.strip()},
                    json={'url': base + part, 'formats': ['rawHtml'], 'onlyMainContent': False, 'timeout': 18000})
                response.raise_for_status()
                html = response.json()['data']['rawHtml']
                if len(html) < 6000000:
                    return parse_media(html, urlsplit(base).path + part)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
            log.warning('listing.media_unavailable', part=part, error_type=type(exc).__name__)
        return {}

    menu, gallery = await asyncio.gather(fetch('/menu'), fetch('/photos'))
    if menu and gallery and menu['restaurant'] != gallery['restaurant']:
        return None
    menus = menu.get('menus', {})
    photos = gallery.get('photos', [])
    log.info('listing.media', pages=len(menus.get('all', [])), photos=len(photos))
    return {'version': version, 'menus': menus, 'photos': photos} if menus or photos else None


def listing_entities(media):
    """Use venue-owned listing fields as evidence for editable dashboard entries."""
    from app.yullo.services.entities.extraction import validate_entity_candidate

    media = media or {}
    details = media.get('details') or {}
    name, address = details.get('Venue'), details.get('Address')
    booking = media.get('bookingUrl')
    entries = []
    if name and address:
        entries.append(('location', {'name': name, 'address': address}, f'{name} · {address}'))
    if booking:
        entries.append(('action', {'kind': 'booking', 'label': 'Book a table', 'destination_url': booking},
                        f'Book a table: {booking}'))
    candidates = []
    for kind, payload, excerpt in entries:
        candidate = validate_entity_candidate({
            'entity_type': kind, 'payload_json': payload,
            'evidence_locators': [{'evidence_excerpt': excerpt}],
        }, excerpt)
        if candidate:
            candidates.append(candidate)
    return candidates


async def dining_media(db, space_id, *, content=None, managed=()):
    from app.yullo.services.sources.resources import _source_query
    from app.yullo.services.sources.service import public_source_asset
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
    from app.models.knowledge_base import KnowledgeBaseItem

    from .swiggy import listing_id

    result = {}
    query = _source_query(space_id).where(KnowledgeBaseItem.item_type == 'url',
                                         KnowledgeBaseItem.source_metadata['dining_media'].isnot(None))
    if content is not None:
        ids = {ref.source_item_id for section in content.sections for item in section.items
               if item.key.startswith('dining:') for ref in item.source_chunks}
        query = query.where(KnowledgeBaseItem.id.in_(ids))
    for source in (await db.scalars(query)).all():
        meta = source.source_metadata or {}
        media = meta.get('dining_media')
        if (media and media.get('version') == (source.source_version or 1)
                and active_chunk_doc_id(source) and public_source_asset(meta)):
            url = (source.source_locator or '').split('?')[0].split('#')[0].rstrip('/')
            swiggy = listing_id(url)
            overview = url.split('/dineout')[0] + '/dineout' if swiggy else zomato_listing_url(url)
            result[str(source.id)] = {'version': media['version'], 'photos': media.get('photos') or [],
                                      'menus': media.get('menus') or {}, 'logo': media.get('logo'),
                                      'listingUrl': overview, 'provider': 'Swiggy' if swiggy else 'Zomato' if overview else None,
                                      'useListingBooking': 'booking' not in managed,
                                      'useListingAddress': 'location' not in managed,
                                      'bookingUrl': media.get('bookingUrl') if 'booking' not in managed and swiggy and media.get('bookingUrl') ==
                                      f'https://www.swiggy.com/restaurants/{swiggy}/dineout/book' else None}
    return result


async def import_missing_media(db, *, user_id, space_id, source_id):
    """Upgrade an older listing without reindexing or overwriting edited content."""
    from app.models.space import Space
    from app.models.knowledge_base import KnowledgeBaseItem
    from app.yullo.services.sources.resources import _source_query
    from app.yullo.services.sources.service import public_source_asset
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id

    query = _source_query(space_id).join(Space, Space.id == KnowledgeBaseItem.space_id).where(
        Space.owner_user_id == user_id, Space.product == 'yullo', Space.active.is_(True),
        KnowledgeBaseItem.id == source_id, KnowledgeBaseItem.item_type == 'url')
    item = await db.scalar(query)
    if not item or not active_chunk_doc_id(item) or not public_source_asset(item.source_metadata):
        return
    url, version = item.source_locator, item.source_version or 1
    if (item.source_metadata.get('dining_media') or {}).get('version') == version:
        return
    media = await listing_media(url, version)
    if media:
        item = await db.scalar(query.with_for_update(of=KnowledgeBaseItem).execution_options(populate_existing=True))
        if (item and (item.source_version or 1) == version and item.source_locator == url and active_chunk_doc_id(item)
                and public_source_asset(item.source_metadata)
                and (item.source_metadata.get('dining_media') or {}).get('version') != version):
            item.source_metadata = {**item.source_metadata, 'dining_media': media}
            await db.flush()
