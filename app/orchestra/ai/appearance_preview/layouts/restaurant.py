"""Compose a first restaurant preview from current, visitor-eligible evidence."""
import asyncio
import re
from urllib.parse import urlsplit

from app.yullo.schemas.appearance import LandingEmphasis, PresentationSection, PresentationSource
from app.yullo.schemas.appearance_preview import AppearancePreviewContent, AppearancePreviewSection
from app.yullo.schemas.retrieval import YulloExecutionContext

_COST = re.compile(
    r'(?:₹|INR\s*)[\d,]+(?:\.\d{1,2})?\s+for two(?: people)?(?:\s*\(approx\.\))?'
    r'(?:\s+without alcohol)?(?:\s+exclusive of applicable taxes and charges, if any)?', re.I
)
_RATING = re.compile(r'([0-5](?:\.\d)?)\s+([\d,]+)\s+Dining Ratings\b', re.I)
_MENU = re.compile(r'\b(Food|Bar|Beverages)\s+(\d{1,3})\s+pages?\b', re.I)
_CUISINES = re.compile(r'\bCuisines\s+(.+?)\s+Top dishes\b', re.I)
_DISHES = re.compile(r'\bTop dishes\s+(.+?)(?=\b(?:(?:Food|Bar|Beverages)\s+\d{1,3}\s+pages?|People Say|Average Cost)\b)', re.I)
_ACCESS = re.compile(r'\b(?:wheelchair accessible|step-free entry|valet parking|indoor seating)\b', re.I)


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

    from app.yullo.services.sources.swiggy import listing_id
    swiggy = listing_id(source.source_locator or '')
    fields = {'Cuisines': ('featured', 'cuisines'), 'Cost for two': ('featured', 'cost'),
              'Dining rating': ('featured', 'rating'), 'Popular dishes': ('services', 'dishes'),
              'Menu link': ('location', 'menu')}
    for row in rows:
        if swiggy and re.search(r'(?:^|\n)(?:Recommended options in|Near .+|Explore restaurants by cuisine)\s*(?:\n|$)', row['text'], re.I):
            break
        text = ' '.join(row['text'].split())
        chunk = row['id']
        if re.match(r'^(Similar restaurants|Restaurants around|Related to)\b', text, re.I):
            break
        lines = [line.strip() for line in row['text'].splitlines() if line.strip()]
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
        if extras := re.findall(r'\b(?:takeaway available|full bar available|live music|EV charging station|free parking|kid friendly|all day breakfast|vegetarian friendly|gluten free options)\b', text, re.I):
            add('services', 'amenities', 'Amenities', ' · '.join(dict.fromkeys(extras))[:240], chunk)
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
        if matches := _ACCESS.findall(text):
            add('services', 'access', 'Access and seating', ' · '.join(dict.fromkeys(matches)), chunk)

    has_menu = bool(by_type['products'])
    if not swiggy and not classified and not (has_menu and 'rating' in keys and 'cost' in keys):
        return []
    from app.yullo.services.sources.service import public_source_asset
    from app.yullo.services.sources.dining import zomato_listing_url
    listing_url = zomato_listing_url(source.source_locator or '')
    if listing_url:
        # Only offer destinations explicitly linked by this listing.
        links = (source.source_metadata or {}).get('assets', {}).get('links', [])
        for path, label in [('menu', 'View full menu'), ('book', 'Book a table')]:
            url = f'{listing_url}/{path}'
            if len(url) <= 240 and any(public_source_asset(link) and link.get('url') == url for link in links):
                anchor = next((row for row in rows if label.lower() in row['text'].lower()
                               or (path == 'menu' and 'See all menus' in row['text'])), None)
                if anchor:
                    add('location', path, label, url, anchor['id'])
    headings = {'location': 'Plan your visit', 'products': 'Menus', 'featured': 'Dining at a glance', 'services': 'Good to know'}
    return [AppearancePreviewSection.model_validate(dict(type=kind, heading=headings[kind], items=items))
            for kind, items in by_type.items() if items]


async def first_restaurant_layout(db, space, current):
    from app.orchestra.ai.prompts.yullo.industry import INDUSTRIES, matches
    from app.orchestra.ai.knowledge.vector_store import get_vector_store
    from app.yullo.services.sources.service import load_chat_sources

    classified = matches(INDUSTRIES['restaurant'].category, space.category)
    if space.purpose != 'business' and not classified:
        return None
    _, sources = await load_chat_sources(db, YulloExecutionContext(space_id=space.id, kb_ids=[]), refresh=True)
    from app.yullo.services.sources.swiggy import listing_id
    from app.yullo.services.sources.dining import zomato_listing_url
    best = []
    for doc, source in list(sources.items())[:6]:
        venue_listing = bool(listing_id(source.source_locator or '') or zomato_listing_url(source.source_locator or ''))
        if space.category and not classified and not venue_listing:
            continue
        rows = await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space.id), doc, list(range(20)))
        if len(rows) == 20:
            rows.extend(await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space.id), doc, list(range(20, 40))))
        rows.sort(key=lambda r: int(r['id'].rsplit(':', 1)[-1]))
        sections = dining_sections(rows, source, classified=classified or venue_listing)
        if sum(len(s.items) for s in sections) > sum(len(s.items) for s in best):
            best = sections
    if not best:
        return None
    order = ['identity', *(section.type.value for section in best), 'prompt_starters']
    by_type = {section.type.value: section for section in current.sections}
    sections = [by_type.get(kind) or PresentationSection(type=kind) for kind in order]
    sections.extend(section for section in current.sections if section.type.value not in order)
    config = current.model_copy(update=dict(
        theme_preset='warm', background_color='#F9EFE7', halo_color='#A46D51',
        landing_emphasis=LandingEmphasis.balanced, presentation_source=PresentationSource.aura,
        manual_section_order=True, sections=sections,
    ))
    # The first-open shortcut must use the same visibility and matching rules as regeneration.
    from app.orchestra.ai.appearance_preview.images import load_appearance_images
    content = AppearancePreviewContent(sections=best)
    images = await load_appearance_images(db, space_id=space.id, content=content, suggest=True)
    images.suggest(content)
    from app.yullo.services.sources.service import public_source_asset
    source_id = str(best[0].items[0].source_chunks[0].source_item_id)
    source = images.sources.get(source_id)
    if not source:
        return config, content
    swiggy = listing_id(source.source_locator or '')
    listing = urlsplit(source.source_locator or '').hostname in ('www.zomato.com', 'zomato.com')
    gallery, covers = {}, {}
    group = None
    inventory = (source.source_metadata or {}).get('assets') or {}
    media = (source.source_metadata or {}).get('dining_media') or {}
    # The surrounding listing also advertises other venues. Match only this venue's gallery.
    venue_images = {url.partition('/DINEOUT_ALL_RESTAURANTS/')[2] for url in media.get('photos', [])}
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
            path = urlsplit(url)
            photo = path.path.partition('/DINEOUT_ALL_RESTAURANTS/')[2]
            if path.hostname == 'dineout-media-assets.swiggy.com' and photo and photo in venue_images:
                gallery.setdefault(photo, asset)
        elif menu := re.fullmatch(r'(food|bar|beverages) menu', label, re.I):
            covers.setdefault('dining:menu-' + menu[1].lower(), asset)
        elif listing:
            photo = re.match(r'https://[a-z0-9.-]+\.zmtcdn\.com/data/pictures/\d+/(\d+)/', url)
            if photo and section and not image.get('destination_url'):
                group = group or photo[1]
                if group == photo[1]:
                    gallery.setdefault(url.split('?')[0], asset)
        elif re.search(r'\b(interior|ambience|dining room|terrace|restaurant|buffet)\b', label, re.I):
            gallery.setdefault(url, asset)
    photos = iter(gallery.values())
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
