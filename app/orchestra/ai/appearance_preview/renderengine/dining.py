"""Compose the same authorized restaurant media for Studio and visitor pages."""
from datetime import date
from urllib.parse import urlsplit

import structlog

from app.yullo.services.sources import providers
from app.yullo.services.sources.dining import listing_photos
from app.yullo.services.sources.restaurant import destination

log = structlog.get_logger(__name__)


async def prepare_listing_gallery(db, source):
    """Rank only the chosen listing when the owner opens Studio."""
    try:
        from sqlalchemy import select

        from app.models.knowledge_base import KnowledgeBaseItem
        from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
        from app.yullo.services.sources.service import public_source_asset

        from .visual_selection import select_gallery

        meta = source.source_metadata or {}
        media = meta.get('dining_media') or {}
        version = source.source_version or 1
        if (media.get('version') != version or not active_chunk_doc_id(source)
                or not public_source_asset(meta)):
            return None
        photos = _eligible_photos(source.source_locator or '', media, meta.get('assets') or {})
        if not photos:
            return None
        cache = meta.get('appearance_gallery') or {}
        result = await select_gallery(
            photos, cached=cache if cache.get('version') == version else None,
            brief='Restaurant listing. Prefer inviting food and interiors. Reject menus, logos and banners.',
            categories=('food', 'ambience'),
        )
        if not result or result == cache:
            return
        # A source may finish extracting or be replaced during the vision request.
        # Never write the projected asset inventory back to the underlying source.
        async with db.begin_nested():
            item = await db.scalar(select(KnowledgeBaseItem).where(
                KnowledgeBaseItem.id == source.id, KnowledgeBaseItem.space_id == source.space_id,
                KnowledgeBaseItem.kb_id == source.kb_id,
            ).with_for_update(skip_locked=True).execution_options(populate_existing=True))
            if (not item or (item.source_version or 1) != version
                    or active_chunk_doc_id(item) != active_chunk_doc_id(source)
                    or not public_source_asset(item.source_metadata or {})):
                return
            selection = {**result, 'version': version}
            item.source_metadata = {**(item.source_metadata or {}), 'appearance_gallery': selection}
        source.source_metadata = {**meta, 'appearance_gallery': selection}
    except Exception as exc:
        log.warning('listing.selection_unavailable', error_type=type(exc).__name__)
    return None


async def dining_media(db, space_id, *, content=None, managed=()):
    from app.models.knowledge_base import KnowledgeBaseItem
    from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
    from app.yullo.services.sources.resources import _source_query
    from app.yullo.services.sources.service import public_source_asset

    result = {}
    query = _source_query(space_id).where(KnowledgeBaseItem.item_type == 'url')
    if content is not None:
        ids = {ref.source_item_id for section in content.sections for item in section.items
               if item.key.startswith('dining:') for ref in item.source_chunks}
        query = query.where(KnowledgeBaseItem.id.in_(ids))
    for source in (await db.scalars(query)).all():
        meta = source.source_metadata or {}
        media = meta.get('dining_media')
        provider, overview = providers.listing(source.source_locator or '')
        if not media and provider == 'EazyDiner':
            media = {'version': source.source_version or 1}
        if (media and media.get('version') == (source.source_version or 1)
                and active_chunk_doc_id(source) and public_source_asset(meta)):
            url = source.source_locator or ''
            result[str(source.id)] = project_listing(
                url, media, meta, managed=managed, provider=provider, overview=overview,
            )
    return result


def _blocked_assets(assets):
    from app.yullo.services.sources.service import public_source_asset
    return {entry['url'].partition('?')[0] for key in ('images', 'links', 'documents')
            for entry in assets.get(key) or [] if isinstance(entry, dict)
            and isinstance(entry.get('url'), str) and not public_source_asset(entry)}


def _eligible_photos(url, media, assets):
    blocked = _blocked_assets(assets)
    return [p for p in listing_photos(url, media, assets)
            if destination(p) and p.partition('?')[0] not in blocked]


def project_listing(url, media, meta, *, managed, provider, overview):
    """Filter individual assets and recheck time-sensitive fields on every read."""
    from .visual_selection import selected_urls

    assets = meta.get('assets') or {}
    blocked = _blocked_assets(assets)

    def allowed(value):
        return value if destination(value) and value.partition('?')[0] not in blocked else None

    photos = _eligible_photos(url, media, assets)
    cache = meta.get('appearance_gallery') or {}
    ranked = selected_urls(cache, photos) if cache.get('version') == media['version'] else None
    # A full website may include press clippings and staff portraits. If vision
    # was unavailable, avoid turning every decoded image into a gallery.
    if not provider and (ranked is None or cache.get('method') != 'vision'):
        supported = set(media.get('venuePhotos') or [])
        candidates = photos if ranked is None else ranked
        ranked = [photo for photo in candidates if photo in supported] if supported else candidates[:3]
    listing = allowed(overview or url)
    menus = {name: pages for name, pages in (media.get('menus') or {}).items()
             if pages and all(allowed(page) for page in pages)}
    offers = [o for o in media.get('offers') or [media.get('offer')] if listing and o and
              (not o.get('validThrough') or o['validThrough'][:10] >= date.today().isoformat())]
    booking = allowed(media.get('bookingUrl'))
    if provider == 'Swiggy' and not providers.swiggy.matches_booking(url, booking):
        booking = None
    can_book = 'booking' not in managed
    return {'version': media['version'], 'photos': ranked if ranked is not None else photos,
            'curated': ranked is not None, 'menus': menus, 'logo': allowed(media.get('logo')),
            'listingUrl': listing, 'provider': provider or (urlsplit(listing).hostname if listing else None),
            'menuUrl': allowed(media.get('menuUrl')),
            'menuLinks': {name: link for name, link in (media.get('menuLinks') or {}).items() if allowed(link)},
            'offer': offers[0] if offers else None, 'offers': offers,
            'useListingBooking': can_book, 'useListingAddress': 'location' not in managed,
            'reservationAvailable': can_book and bool(media.get('reservationAvailable') or provider == 'Swiggy'),
            'bookingUrl': booking if can_book else None}
