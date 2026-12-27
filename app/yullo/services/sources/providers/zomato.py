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
    images = state.get('entities', {}).get('IMAGES', {})
    for section in ('SECTION_GALLERY_PHOTOS', 'SECTION_IMAGE_CAROUSEL'):
        for entity in sections.get(section, {}).get('entities', []):
            for key in entity.get('entity_ids', []):
                url = images.get(key, {}).get('url', '').split('?')[0]
                if _IMAGE.fullmatch(url) and f'/{rid}/' in url and url not in photos:
                    photos.append(url)
    listing = {'menus': result, 'photos': photos[:16], 'restaurant': rid}
    try:
        listing.update(_venue(sections))
    except (TypeError, ValueError, AttributeError, KeyError):
        log.warning('listing.invalid_venue_fields')
    return listing


def _venue(sections):
    from ..restaurant import _text, dining_promotions, weekly_hours

    basic = sections.get('SECTION_BASIC_INFO') or {}
    details = sections.get('SECTION_RES_DETAILS') or {}
    contact = sections.get('SECTION_RES_CONTACT') or {}
    fields = {'Venue': basic.get('name'), 'Address': contact.get('address'),
              'Cuisines': basic.get('cuisine_string')}
    if contact.get('is_phone_available'):
        fields['Phone'] = (contact.get('phoneDetails') or {}).get('phoneStr')
    times = (basic.get('timing') or {}).get('customised_timings') or {}
    fields['Opening hours'] = weekly_hours((v.get('days'), v.get('timing'))
                                           for v in times.get('opening_hours') or [] if isinstance(v, dict))
    rating = ((basic.get('rating_new') or {}).get('ratings') or {}).get('DINING') or {}
    score, votes = _text(rating.get('rating')), _text(rating.get('reviewCount'))
    if re.fullmatch(r'[0-5](?:\.\d)?', score) and re.fullmatch(r'[\d,]+', votes):
        fields['Dining rating'] = f'{score} · {votes} dining ratings'
    for row in (details.get('CFT_DETAILS') or {}).get('cfts') or []:
        if isinstance(row, dict) and re.search('for two', _text(row.get('title')), re.I):
            fields['Cost for two'] = ' '.join(_text(row.get(k)) for k in ('title', 'subtitle'))
            break
    highlights = (details.get('HIGHLIGHTS') or {}).get('highlights') or []
    fields['Amenities'] = ' · '.join(_text(h.get('text')) for h in highlights
                                     if isinstance(h, dict) and h.get('type') == 'AVAILABLE')
    entries = (sections.get('SECTION_DINING_OFFERS_V2') or {}).get('offers') or []
    counts = {}
    for menu in (details.get('IMAGE_MENUS') or {}).get('menus') or []:
        if isinstance(menu, dict) and (count := re.fullmatch(r'(\d{1,3}) pages?', _text(menu.get('subtitle')), re.I)):
            counts[_text(menu.get('label')).lower()] = int(count[1])
    return {'menuCounts': counts, 'details': {k: _text(v) for k, v in fields.items() if _text(v)},
            'offers': dining_promotions(entries)}


def overview_media(html, base):
    try:
        if html and len(html) <= 6000000:
            return parse_media(html.decode('utf-8', 'replace') if isinstance(html, bytes) else html,
                               urlsplit(base).path)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        log.warning('listing.invalid_overview')
    return {}


async def fetch_media(url, version, *, menus_only=False):
    base = zomato_listing_url(url)
    if not base or not settings.FIRECRAWL_API_KEY:
        return None

    async def fetch(client, part, key):
        for attempt in range(1 if menus_only else 2):
            try:
                response = await client.post(settings.FIRECRAWL_BASE_URL.rstrip('/') + '/v2/scrape',
                    headers={'Authorization': 'Bearer ' + settings.FIRECRAWL_API_KEY.strip()},
                    json={'url': base + part, 'formats': ['rawHtml'], 'onlyMainContent': False,
                          'timeout': 18000 if not attempt else 28000}, timeout=20 if not attempt else 30)
                response.raise_for_status()
                html = response.json()['data']['rawHtml']
                if len(html) >= 6000000:
                    return {}
                data = parse_media(html, urlsplit(base).path + part)
                if data.get(key):
                    return data
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
                log.warning('listing.media_unavailable', part=part, attempt=attempt + 1, error_type=type(exc).__name__)
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (400, 401, 402, 403, 404, 429):
                    break
        return {}

    async with httpx.AsyncClient() as client:
        if menus_only:
            return await fetch(client, '/menu', 'menus')
        menu, gallery = await asyncio.gather(fetch(client, '/menu', 'menus'), fetch(client, '/photos', 'photos'))
    if menu and gallery and menu['restaurant'] != gallery['restaurant']:
        return None
    menus = menu.get('menus', {})
    photos = gallery.get('photos') or menu.get('photos', [])
    log.info('listing.media', pages=len(menus.get('all', [])), photos=len(photos))
    if menu or gallery:
        return {'version': version, 'menus': menus, 'photos': photos,
                'restaurant': (menu or gallery)['restaurant'],
                'details': {**gallery.get('details', {}), **menu.get('details', {})}}
    return None


def gallery_group(url):
    match = re.match(r'https://[a-z0-9.-]+\.zmtcdn\.com/data/pictures/\d+/(\d+)/', url)
    return match[1] if match else None
