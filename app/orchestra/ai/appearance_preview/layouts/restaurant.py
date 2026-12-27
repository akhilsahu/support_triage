"""Compose a first restaurant preview from current, visitor-eligible evidence."""
import asyncio
import re

from app.yullo.schemas.appearance import LandingEmphasis, PresentationSection, PresentationSource
from app.yullo.schemas.appearance_preview import AppearancePreviewContent, AppearancePreviewSection
from app.yullo.schemas.retrieval import YulloExecutionContext
from app.yullo.services.sources import providers

_COST = re.compile(
    r'(?:₹|INR\s*)[\d,]+(?:\.\d{1,2})?\s+for two(?: people)?(?:\s*\(approx\.\))?'
    r'(?:\s+without alcohol)?(?:\s+exclusive of applicable taxes and charges, if any)?', re.I
)
_RATING = re.compile(r'([0-5](?:\.\d)?)\s+([\d,]+)\s+Dining Ratings\b', re.I)
_MENU = re.compile(r'\b(Food|Bar|Beverages)\s+(\d{1,3})\s+pages?\b', re.I)
_CUISINES = re.compile(r'\bCuisines\s+(.+?)\s+Top dishes\b', re.I)
_DISHES = re.compile(r'\bTop dishes\s+(.+?)(?=\b(?:(?:Food|Bar|Beverages)\s+\d{1,3}\s+pages?|People Say|Average Cost)\b)', re.I)
_ACCESS = re.compile(r'\b(?:wheelchair accessible|step-free entry|valet parking|indoor seating)\b', re.I)

# Soft canvas, deeper ink. Only unambiguous whole words in the venue name
# influence the starter design, never dish names or nearby listings.
_PALETTES = {
    'pink': ('#FFE7F1', '#AD285E'), 'rose': ('#FCE6EC', '#A53552'),
    'red': ('#FCE8E6', '#A12B27'), 'orange': ('#FFF0DB', '#A14714'),
    'gold': ('#FFF3D6', '#895914'), 'yellow': ('#FFF6CF', '#805912'),
    'green': ('#E4F4E8', '#206741'), 'teal': ('#DCF4F1', '#10635E'),
    'blue': ('#E5F0FF', '#265991'), 'purple': ('#F1E8FF', '#7137A2'),
    'violet': ('#F1E8FF', '#7137A2'),
}


def _dining_palette(name, current):
    colors = {_PALETTES[w] for w in re.findall(r'\w+', (name or '').casefold()) if w in _PALETTES}
    canvas, ink = next(iter(colors)) if len(colors) == 1 else ('#F9EFE7', '#A46D51')
    palette = {'background_color': canvas, 'halo_color': ink}
    if len(colors) == 1 and not current.accent_color:
        palette['accent_color'] = ink
    return {key: value for key, value in palette.items()
            if key not in current.sampled_colors and not getattr(current, key)}


def dining_sections(rows, source, *, classified):
    by_type = {'featured': [], 'location': [], 'products': [], 'services': []}
    keys = set()

    def add(section, key, title, description, chunk):
        if key in keys or len(by_type[section]) >= 4:
            return
        keys.add(key)
        by_type[section].append(dict(
            key=f'dining:{key}', title=title, description=description,
            source='grounded', sourceChunks=[dict(sourceItemId=source.id,
                sourceVersion=source.source_version or 1, chunkId=chunk)],
        ))

    provider, overview = providers.listing(source.source_locator or '')
    eazydiner, swiggy = provider == 'EazyDiner', provider == 'Swiggy'
    media = (source.source_metadata or {}).get('dining_media') or {}
    if media.get('version') != (source.source_version or 1):
        media = {}
    classified = classified or bool(media)
    venue = (media.get('details') or {}).get('Venue')
    row_prefix = f'{venue} · ' if venue else ''
    fields = {'Cuisines': ('featured', 'cuisines'), 'Cost for two': ('featured', 'cost'),
              'Dining rating': ('featured', 'rating'), 'Popular dishes': ('services', 'dishes'),
              'Amenities': ('services', 'amenities'), 'Menu link': ('location', 'menu')}
    for row in rows:
        if swiggy and re.search(r'(?:^|\n)(?:Recommended options in|Near .+|Explore restaurants by cuisine)\s*(?:\n|$)', row['text'], re.I):
            break
        text = ' '.join(row['text'].split())
        chunk = row['id']
        if re.match(r'^(Similar restaurants|Restaurants around|Related to)\b', text, re.I):
            break
        lines = [line.strip().removeprefix(row_prefix) for line in row['text'].splitlines() if line.strip()]
        for index, line in enumerate(lines):
            field, _, value = line.partition(': ')
            if (classified or swiggy) and field in fields and 0 < len(value) <= 240 and (field != 'Menu link' or swiggy):
                kind, key = fields[field]
                add(kind, key, 'View full menu' if key == 'menu' else field, value, chunk)
            if address := re.fullmatch(r'(?:Address|Location)\s*:\s*(.{8,200})', line, re.I):
                add('featured', 'address', 'Address', address[1], chunk)
            if hours := re.fullmatch(r'(?:Opening hours|Hours|Timings)\s*:\s*(.{3,150})', line, re.I):
                add('location', 'hours', 'Opening hours', hours[1], chunk)
            if phone := re.fullmatch(r'(?:(?:Call|Phone|Tel)\s*:?\s*|(?=\+))([+]?\d[\d ()-]{6,20}\d)', line, re.I):
                add('location', 'phone', 'Phone', phone[1], chunk)
            if hours := re.fullmatch(r'(?:Open now|Closed now)\s*[-–]?\s*(.{3,65})\s*\(Today\)', line, re.I):
                # A snapshot for one day cannot establish a recurring schedule or current status.
                if re.search(r'\d', hours[1]):
                    add('location', 'hours', 'Hours on the day listed', hours[1].strip(), chunk)
                if index and 10 <= len(lines[index-1]) <= 200 and ',' in lines[index-1]:
                    add('featured', 'address', 'Address', lines[index-1], chunk)
            if (classified or swiggy) and line.lower() == 'cuisines' and index + 1 < len(lines) and len(lines[index + 1]) <= 120:
                add('featured', 'cuisines', 'Cuisines', lines[index + 1], chunk)
            if index and lines[index-1] == 'Delivery Ratings' and ',' in line and len(line) <= 180:
                add('featured', 'cuisines', 'Cuisines', line.replace(' ,', ','), chunk)
            if line.lower() in {'top dishes', 'popular dishes'} and len(lines) > index + 1:
                dishes = []
                for dish in lines[index+1:]:
                    if re.match(r'(?:Food|Bar|Beverages)(?: menu)?$|People Say|Average Cost|Cuisines|Amenities|\d+ pages?', dish, re.I):
                        break
                    if len(dish) <= 65:
                        dishes.append(dish)
                if dishes and len(', '.join(dishes)) <= 160:
                    add('services', 'dishes', 'Dish highlights', ', '.join(dishes), chunk)
        if not eazydiner and (extras := re.findall(r'\b(?:takeaway available|full bar available|live music|EV charging station|free parking|kid friendly|all day breakfast|vegetarian friendly|gluten free options)\b', text, re.I)):
            add('services', 'amenities', 'Amenities', ' · '.join(dict.fromkeys(extras))[:240], chunk)
        if eazydiner:
            for detail in providers.eazydiner.indexed_details(text, row['text']):
                add(*detail, chunk)
        costs = list(_COST.finditer(text))
        if costs:
            cost = max(costs, key=lambda value: len(value[0]))
            # An overview price may omit its qualifications. Use the qualified occurrence.
            if swiggy or ('without alcohol' in cost[0].lower() and 'exclusive of applicable taxes' in cost[0].lower()):
                add('featured', 'cost', 'Approximate cost for two', cost[0], chunk)
        if rating := _RATING.search(text):
            add('featured', 'rating', 'Dining rating', f'{rating[1]} · {rating[2]} dining ratings', chunk)
        for menu in _MENU.finditer(text):
            add('products', f'menu-{menu[1].lower()}', f'{menu[1].title()} menu', f'{menu[2]} pages listed', chunk)
        if (cuisines := _CUISINES.search(text)) and len(cuisines[1]) <= 180:
            add('featured', 'cuisines', 'Cuisines', cuisines[1], chunk)
        if (dishes := _DISHES.search(text)) and len(dishes[1]) <= 160:
            add('services', 'dishes', 'Dish highlights', dishes[1], chunk)
        if not eazydiner and 'Amenities' not in (media.get('details') or {}) and (matches := _ACCESS.findall(text)):
            add('services', 'access', 'Access and seating', ' · '.join(dict.fromkeys(matches)), chunk)

    # An imported menu, gallery or reservation may be the only structured evidence.
    # Anchor the section in the actual indexed source, even on sparse pages.
    if media and not any(item['key'] != 'dining:address' for item in by_type['featured']):
        for field in ('Venue', 'Menu pages', 'Accepts reservations'):
            value = (media.get('details') or {}).get(field)
            anchor = next((r for r in rows if value and f'{field}: {value}' in r['text']), None)
            if anchor:
                add('featured', 'venue', field, value, anchor['id'])
                break
    has_menu = bool(by_type['products'])
    if not swiggy and not classified and not (has_menu and 'rating' in keys and 'cost' in keys):
        return []
    from app.yullo.services.sources.service import public_source_asset
    listing_url = overview if provider in ('EazyDiner', 'Zomato') else None
    if listing_url:
        # Only offer destinations explicitly linked by this listing.
        links = (source.source_metadata or {}).get('assets', {}).get('links', [])
        for path, label in [('menu', 'View full menu'), ('book', 'Book a table')]:
            if path == 'menu' and media.get('menus'):
                continue
            url = f'{listing_url}/{path}'
            if len(url) <= 240 and any(public_source_asset(link) and link.get('url') == url for link in links):
                anchor = next((row for row in rows if label.lower() in row['text'].lower()
                               or (path == 'menu' and ('See all menus' in row['text']
                                   or (eazydiner and re.search(r'\[menu\]\(|\bView menu\b', row['text'], re.I))))), None)
                if anchor:
                    add('location', path, label, url, anchor['id'])
    headings = {'location': 'Plan your visit', 'products': 'Menus', 'featured': 'Dining at a glance', 'services': 'Good to know'}
    return [AppearancePreviewSection.model_validate(dict(type=kind, heading=headings[kind], items=items))
            for kind, items in by_type.items() if items]


async def first_restaurant_layout(db, space, current, *, listing_only=False):
    from app.orchestra.ai.knowledge.vector_store import get_vector_store
    from app.orchestra.ai.prompts.yullo.industry import INDUSTRIES, matches
    from app.yullo.services.sources.service import load_chat_sources

    classified = matches(INDUSTRIES['restaurant'].category, space.category)
    if space.purpose != 'business' and not classified:
        return None
    _, sources = await load_chat_sources(db, YulloExecutionContext(space_id=space.id, kb_ids=[]), refresh=True)
    best = []
    for doc, source in list(sources.items())[:6]:
        recognized, _ = providers.listing(source.source_locator or '')
        media = (source.source_metadata or {}).get('dining_media') or {}
        imported = bool(media) and media.get('version') == (source.source_version or 1)
        if listing_only and not (imported or recognized == 'EazyDiner'):
            continue
        venue_source = imported or bool(recognized)
        if space.category and not classified and not recognized:
            continue
        rows = await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space.id), doc, list(range(20)))
        if len(rows) == 20:
            rows.extend(await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space.id), doc, list(range(20, 40))))
        rows.sort(key=lambda r: int(r['id'].rsplit(':', 1)[-1]))
        sections = dining_sections(rows, source, classified=classified or venue_source)
        if sum(len(s.items) for s in sections) > sum(len(s.items) for s in best):
            best = sections
    if not best:
        return None
    order = ['identity', *(section.type.value for section in best), 'prompt_starters']
    by_type = {section.type.value: section for section in current.sections}
    sections = [by_type.get(kind) or PresentationSection(type=kind) for kind in order]
    sections.extend(section for section in current.sections if section.type.value not in order)
    config = current.model_copy(update=dict(
        theme_preset='warm', **_dining_palette(space.display_name, current),
        landing_emphasis=LandingEmphasis.balanced, presentation_source=PresentationSource.aura,
        manual_section_order=True, sections=sections,
    ))
    content = AppearancePreviewContent(sections=best)
    selected_source_id = best[0].items[0].source_chunks[0].source_item_id
    selected = next(source for source in sources.values() if source.id == selected_source_id)
    from app.orchestra.ai.appearance_preview.renderengine.dining import prepare_listing_gallery
    await prepare_listing_gallery(db, selected)
    media = (selected.source_metadata or {}).get('dining_media') or {}
    selected_provider, _ = providers.listing(selected.source_locator or '')
    if selected_provider == 'EazyDiner' or (
        media.get('version') == (selected.source_version or 1)
        and not selected_provider
    ):
        # The dining media projection already supplies venue-scoped photos.
        return config, content
    # The first-open shortcut must use the same visibility and matching rules as regeneration.
    from app.orchestra.ai.appearance_preview.images import load_appearance_images
    images = await load_appearance_images(db, space_id=space.id, content=content, suggest=True)
    images.suggest(content)
    from app.yullo.services.sources.service import public_source_asset
    source_id = str(best[0].items[0].source_chunks[0].source_item_id)
    source = images.sources.get(source_id)
    if not source:
        return config, content
    swiggy, listing = selected_provider == 'Swiggy', selected_provider == 'Zomato'
    gallery, covers = {}, {}
    group = None
    inventory = (source.source_metadata or {}).get('assets') or {}
    media = (source.source_metadata or {}).get('dining_media') or {}
    # The surrounding listing also advertises other venues. Match only this venue's gallery.
    venue_images = {providers.swiggy.gallery_key(url) for url in media.get('photos', [])}
    for image in inventory.get('images') or []:
        if not public_source_asset(image):
            continue
        url = image.get('url') or ''
        asset = images.aliases.get(url)
        if not asset:
            continue
        label = image.get('alt') or image.get('title') or ''
        section = image.get('section') or ''
        if re.search(r'\b(logo|icon|related|similar|advertisement|featured in)\b', f'{section} {label}', re.I):
            continue
        if swiggy:
            photo = providers.swiggy.gallery_key(url)
            if photo and photo in venue_images:
                gallery.setdefault(photo, asset)
        elif menu := re.fullmatch(r'(food|bar|beverages) menu', label, re.I):
            covers.setdefault('dining:menu-' + menu[1].lower(), asset)
        elif listing:
            photo = providers.zomato.gallery_group(url)
            if photo and section and not image.get('destination_url'):
                group = group or photo
                if group == photo:
                    gallery.setdefault(url.split('?')[0], asset)
        elif re.search(r'\b(interior|ambience|dining room|terrace|restaurant|buffet)\b', label, re.I):
            gallery.setdefault(url, asset)
    # Ranked listing photos are served once via diningMedia, independent of fact cards.
    selection = (source.source_metadata or {}).get('appearance_gallery') or {}
    curated = selection.get('version') == (source.source_version or 1) and (listing or swiggy)
    photos = iter(()) if curated else iter(gallery.values())
    for section in content.sections:
        for item in section.items:
            if section.type.value == 'featured':
                asset = next(photos, None)
            elif section.type.value == 'products':
                asset = covers.get(item.key)
            else:
                asset = None
            if asset:
                item.asset_id, item.image_url = asset['id'], asset['preview_url']
            elif listing or swiggy:
                # Generic term matches can pick a neighbouring listing or another menu's cover.
                item.asset_id, item.image_url = None, None
    return config, content
