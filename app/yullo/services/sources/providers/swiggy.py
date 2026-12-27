"""Read venue-owned widgets from a public Swiggy Dineout listing."""
import asyncio
import json
import re
from urllib.parse import urlsplit

import structlog
from bs4 import BeautifulSoup

log = structlog.get_logger(__name__)

_LISTING = re.compile(r'https://(?:www\.)?swiggy\.com/restaurants/(?:[\w-]+/){1,3}[\w-]+-(\d+)/dineout(?:/(?:menu|photos))?/?', re.I)


def listing_id(url):
    match = _LISTING.fullmatch(re.split(r'[?#]', url, maxsplit=1)[0])
    return match.group(1) if match else None


def matches_booking(url, target):
    rid = listing_id(url)
    return bool(rid and target == f'https://www.swiggy.com/restaurants/{rid}/dineout/book')


def _image_url(value):
    if isinstance(value, str) and re.fullmatch(r'DINEOUT_ALL_RESTAURANTS/IMAGES/[\w./-]+', value) and '..' not in value:
        return 'https://dineout-media-assets.swiggy.com/swiggy/image/upload/fl_lossy,f_auto,q_auto/' + value
    return None


def read_listing(html, url):
    from ..restaurant import booking_offers, weekly_hours

    rid = listing_id(url)
    if not rid or not html or len(html) > 6_000_000:
        return {}
    soup = BeautifulSoup(html, 'html.parser')
    node = soup.find('script', id='__NEXT_DATA__')
    if not node:
        return {}
    props = json.loads(node.get_text())['props']['pageProps']
    if str(props.get('restaurantId')) != rid:
        return {}
    logo = None
    details = {}
    for tag in soup.find_all('script', type='application/ld+json'):
        try:
            record = json.loads(tag.get_text())
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get('@type') != 'Restaurant' or listing_id(str(record.get('url', ''))) != rid:
            continue
        details = {'Venue': record.get('name'), 'Address': (record.get('address') or {}).get('streetAddress'),
                   'Phone': record.get('telephone'), 'Cost for two': record.get('priceRange')}
        value = record.get('logo')
        if isinstance(value, dict):
            value = value.get('contentUrl') or value.get('url')
        if isinstance(value, str):
            logo = _image_url(value)
            if not logo and re.fullmatch(r'https://dineout-media-assets\.swiggy\.com/swiggy/image/upload/[\w.,/-]+', value) and '..' not in value:
                logo = value
        rating = record.get('aggregateRating') or {}
        if rating.get('ratingValue') and rating.get('reviewCount'):
            details['Dining rating'] = f"{rating['ratingValue']} · {rating['reviewCount']} ratings"
        break
    booking = None
    offers = []
    photos = []
    menus = {}
    for wrapper in props['widgetResponse']['cards']:
        card = wrapper.get('card', {}).get('card', {})
        if card.get('@type', '').endswith('.EntityInfoWithMasthead'):
            timing = (card.get('info') or {}).get('timingsInfo') or {}
            rows = (timing.get('outletTiming') or {}).get('infoList') or []
            if hours := weekly_hours((r.get('title'), r.get('subtitle')) for r in rows if isinstance(r, dict)):
                details['Opening hours'] = hours
        if card.get('@type', '').endswith('.DealAndOfferInfo') and not offers:
            # The first displayed segment is the listing snapshot. Other days can differ.
            for day in (card.get('dayWiseOfferInfo') or [])[:1]:
                for tab in (day.get('tabsOfferInfo') or {}).get('offersTab') or []:
                    if (tab.get('tabInfo') or {}).get('id') == 'PREBOOK':
                        offers = booking_offers((tab.get('tabOffers') or {}).get('offers'), booking_group=True)
        if str(card.get('title', '')).startswith('Amenities') and isinstance(card.get('element'), list):
            details['Amenities'] = ' · '.join(v for v in card['element'] if isinstance(v, str))
        for action in card.get('ctas') or []:
            if not isinstance(action, dict) or action.get('text', '').lower() != 'book a table':
                continue
            target = str(action.get('link', '')).partition('?')[0]
            if matches_booking(url, target):
                # Let the visitor choose a date instead of retaining the import date.
                booking = target
        anchor = (card.get('scrollAnchor') or {}).get('id')
        if anchor == 'menu' and card.get('title') == 'Popular dishes':
            details['Popular dishes'] = ', '.join(card.get('element', []))
        if anchor == 'menu' and isinstance(card.get('title'), dict) and card['title'].get('info') == 'Cuisines':
            details['Cuisines'] = (card.get('description') or {}).get('info')
        if anchor == 'menu' and card.get('@type', '').endswith('.MenuImages'):
            for group in card.get('mediaCards', [])[:15]:
                label = str(group.get('title', '')).lower()
                files = group.get('files', [])
                if not re.fullmatch(r'[\w -]{1,40}', label) or not 0 < len(files) <= 150:
                    continue
                pages = [_image_url(file.get('url')) if file.get('type') == 'IMAGE' else None for file in files]
                if all(pages):
                    menus[label] = pages
        if anchor != 'photos':
            continue
        for item in card.get('info', []):
            image = item.get('imageCardInfo', {}).get('imageId', '')
            href = _image_url(image)
            if href and href not in photos:
                photos.append(href)
    menu = url.split('/dineout')[0] + '/dineout/menu'
    if soup.find('a', href=lambda href: href in (menu, urlsplit(menu).path)):
        details['Menu link'] = menu
    details = {k: ' '.join(v.split()) for k, v in details.items() if isinstance(v, str) and 0 < len(v) <= 240}
    return {'details': details, 'photos': photos[:16], 'menus': menus, 'logo': logo,
            'bookingUrl': booking, 'offers': offers}


async def fetch_media(url, version, source_html):
    if listing_id(url):
        try:
            if source_html is None:
                from app.orchestra.ai.ingestion.scraper.registry import fetch_url
                source_html = (await fetch_url(url, mode='quick')).raw
            result = await asyncio.to_thread(read_listing, source_html, url)
            return {'version': version, **result} if any(result.values()) else None
        except Exception as exc:
            log.warning('listing.swiggy_unavailable', error_type=type(exc).__name__)
            return None


def gallery_key(url):
    path = urlsplit(url)
    if path.hostname == 'dineout-media-assets.swiggy.com':
        return path.path.partition('/DINEOUT_ALL_RESTAURANTS/')[2]
