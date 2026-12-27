"""Normalize restaurant evidence for indexing, dashboard records and Appearance."""
import asyncio
import re

import structlog

from . import providers

log = structlog.get_logger(__name__)


def listing_rows(fields):
    """Keep subject, label and complete value on the same citable line."""
    venue = fields.get('Venue')
    for label, value in fields.items():
        prefix = f'{venue} · ' if venue and label != 'Venue' else ''
        yield label, value, f'{prefix}{label}: {value}'


def listing_candidates(fields, text):
    venue = fields.get('Venue')
    if not venue:
        return
    lines = set(text.splitlines())
    for label, value, quote in listing_rows(fields):
        if label in {'Venue', 'Address', 'Menu link', 'Phone'}:
            # These are already managed as destinations or editable entities.
            continue
        if quote in lines:
            yield dict(subject=venue, label=label, value=value, evidence_excerpt=quote)


async def listing_media(url, version, *, source_html=None, assets=None, text='', extra=None):
    """Use the shared page first. Optional readers may supply higher fidelity fields."""
    from .restaurant import read_restaurant

    provider, overview = providers.listing(url)
    if extra is None:
        if provider == 'Swiggy':
            extra = await providers.swiggy.fetch_media(url, version, source_html)
        elif provider == 'Zomato':
            extra = await providers.zomato.fetch_media(url, version)
    extra = extra or {}
    expected = {name.lower(): int(count) for name, count in re.findall(
        r'(?im)^#{1,5} ([\w -]{1,40})\n\s*(\d{1,3}) pages?\s*$', text[:16000])}
    if provider == 'Zomato':
        page = await asyncio.to_thread(providers.zomato.overview_media, source_html, overview)
        if page and extra and page['restaurant'] != extra.get('restaurant'):
            # A redirected branch must never inherit another restaurant's gallery.
            log.warning('listing.branch_mismatch')
            extra = {}
        expected.update(page.get('menuCounts') or {})
        groups = extra.get('menus') or {}
        if groups and any(len(groups.get(name, [])) < count for name, count in expected.items()):
            retry = await providers.zomato.fetch_media(url, version, menus_only=True)
            if retry and retry.get('restaurant') == extra.get('restaurant'):
                for name, pages in retry.get('menus', {}).items():
                    if len(pages) > len(groups.get(name, [])):
                        groups[name] = pages
        extra = {**extra, 'details': {**extra.get('details', {}), **page.get('details', {})},
                 'photos': extra.get('photos') or page.get('photos'),
                 'offers': page.get('offers'), 'menus': extra.get('menus') or page.get('menus')}
    try:
        shared = await asyncio.to_thread(
            read_restaurant, source_html, overview or url, assets or {}, known=bool(provider), text=text)
    except Exception as exc:
        log.warning('listing.reader_failed', error_type=type(exc).__name__)
        shared = {}
    if not shared and not any(extra.values()):
        return None
    details = {**shared.get('details', {}), **extra.get('details', {})}
    media = {**shared, **{k: v for k, v in extra.items() if v}, 'version': version, 'details': details}
    if expected and any(len((media.get('menus') or {}).get(name, [])) < count for name, count in expected.items()):
        media['incompleteMenus'] = True
    if menu := details.get('Menu link'):
        media['menuUrl'] = menu
    if media.get('menus'):
        # Named groups may duplicate the site's aggregate menu.
        count = len({page for pages in media['menus'].values() for page in pages})
        details['Menu pages'] = str(count)
        for label, pages in media['menus'].items():
            if label != 'all':
                details[f'{label.title()} menu'] = f'{len(pages)} pages'
    if media.get('reservationAvailable'):
        details['Accepts reservations'] = 'Yes'
    offers = media.get('offers') or []
    if offers:
        media['offer'] = offers[0]  # Compatibility for existing single-offer clients.
        for index, offer in enumerate(offers, 1):
            if offer.get('description'):
                kind = 'Dining' if offer.get('kind') == 'dining' else 'Booking'
                details[f'{kind} offer {index} (confirm availability)'] = offer['description']
    if not any((details, media.get('menus'), media.get('photos'), media.get('menuUrl'), media.get('bookingUrl'))):
        return None
    log.info('listing.normalized', provider=provider or 'website', menu_groups=len(media.get('menus') or {}),
             menu_link=bool(media.get('menuUrl')), booking=bool(media.get('bookingUrl') or media.get('reservationAvailable')),
             offer=bool(media.get('offer')), photos=len(media.get('photos') or []))
    return media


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


def listing_photos(url, media, assets):
    """Only consider this venue's gallery, never menu pages or nearby listings."""
    from .providers.eazydiner import venue_listing, venue_photos
    from .service import public_source_asset

    if listing := venue_listing(url):
        images = [*assets.get('images', []), *({'url': url} for url in (media or {}).get('photos', []))]
        photos = venue_photos(listing, {'images': images}, visible=public_source_asset)
    else:
        photos = (media or {}).get('photos') or []
    blocked = {item['url'].partition('?')[0] for item in assets.get('images') or []
               if isinstance(item, dict) and isinstance(item.get('url'), str) and not public_source_asset(item)}
    return list(dict.fromkeys(photo for photo in photos
                              if isinstance(photo, str) and photo.partition('?')[0] not in blocked))


async def import_missing_media(db, *, user_id, space_id, source_id):
    """Upgrade an older listing without reindexing or overwriting edited content."""
    from app.models.knowledge_base import KnowledgeBaseItem
    from app.models.space import Space
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
    from app.yullo.services.sources.resources import _source_query
    from app.yullo.services.sources.service import public_source_asset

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
