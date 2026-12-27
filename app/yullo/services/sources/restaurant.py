"""Read public, single-venue evidence from a page, independent of its publisher."""
import json
import re
from datetime import date
from urllib.parse import parse_qsl, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.orchestra.ai.knowledge.retrieval.images_retrieval import safe_image_url

_VENUES = {'restaurant', 'foodestablishment', 'cafeorcoffeeshop', 'barorpub', 'bakery',
           'icecreamshop', 'fastfoodrestaurant', 'brewery', 'winery'}
_MENU = re.compile(r'^(?:(?:our|see|view|download|explore|full|the) )*(?:(\w+) )?menus?(?: pdf)?$', re.I)
_BOOK = re.compile(r'^(?:book (?:now|a table|table)|reserve(?: a table| now)?|(?:make a )?reservations?)$', re.I)
_SKIP = re.compile(r'recommend|nearby|similar|related|sponsor|advert|other restaurants', re.I)
_IMAGE = re.compile(r'\.(?:png|webp|jpe?g|avif)$', re.I)


def _list(value):
    return value if isinstance(value, list) else [value] if value else []


def _text(value):
    if isinstance(value, int | float) and not isinstance(value, bool):
        value = str(value)
    if isinstance(value, str) and len(value) <= 240 and not re.search(r'[<>\x00]', value):
        return ' '.join(value.split())
    return ''


def _field(value, *keys):
    if isinstance(value, dict):
        return next((value[key] for key in keys if value.get(key)), None)
    return value


def destination(value, base='', *, image=False):
    """Only stable public destinations. Never forward session or booking parameters."""
    if not isinstance(value, str) or not value.strip() or len(value) > 1500:
        return None
    try:
        url = safe_image_url(urljoin(base, value.strip()))
        if not url or not url.startswith('https://'):
            return None
        parts = urlsplit(url)
        if (parts.port not in (None, 443) or not re.fullmatch(r'(?:[\w-]+\.)+[a-zA-Z]{2,}', parts.hostname)
                or parts.hostname.endswith(('.local', '.internal', '.localhost'))):
            return None
        if any(re.search(r'token|session|password|signature|auth|email|phone|secret|^key$', key, re.I)
               or (not image and key.lower() in {'date', 'time', 'pax', 'redirect', 'returnurl'})
               for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
            return None
        if image and not _IMAGE.search(parts.path):
            return None
        return url
    except ValueError:
        return None


def _schema_records(data):
    for node in _list(data):
        if not isinstance(node, dict):
            continue
        if any(str(t).lower().split('/')[-1] in _VENUES for t in _list(node.get('@type'))):
            yield node
        for key in ('@graph', 'mainEntity', 'department', 'subOrganization', 'location'):
            if isinstance(node.get(key), dict | list):
                yield from _schema_records(node[key])


def _page_records(data, base):
    # Walk data containers only. Drop recommendation, customer and transaction subtrees.
    pending = [data]
    for _ in range(1500):
        if not pending:
            return
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node[:25])
        if not isinstance(node, dict):
            continue
        if _text(node.get('name')) and node.get('url') and (
                any(k in node for k in ('servesCuisine', 'cuisines', 'cost_for_two', 'acceptsReservations'))
                or ('menus' in node and any(k in node for k in ('reservation_status', 'cuisine', 'restaurantId')))):
            if _same_page(node['url'], base):
                yield node
            continue
        for key, child in node.items():
            if (isinstance(child, dict | list) and not _SKIP.search(key)
                    and not re.search('user|customer|session|profile|review|order|cart|account|payment', key, re.I)):
                pending.append(child)


def _same_page(value, base):
    resolved = destination(value, base)
    if not resolved:
        return False

    def identity(url):
        parts = urlsplit(url)
        return (parts.hostname.removeprefix('www.'), parts.path.rstrip('/'),
                [(key, value) for key, value in parse_qsl(parts.query) if not key.startswith('utm_')])
    return identity(resolved) == identity(base)


def _records(soup, base):
    schema, embedded = [], []
    for script in soup.select('script[type="application/ld+json"], script[type="application/json"]')[:60]:
        try:
            data = json.loads(script.string or '')
            if script.get('type') == 'application/ld+json':
                schema.extend(_schema_records(data))
            else:
                embedded.extend(_page_records(data, base))
        except (ValueError, RecursionError):
            continue
    # A directory can describe dozens of venues. Never combine their fields.
    def combine(records):
        # The same page may emit a minimal SEO card and a richer menu record.
        result = {}
        for row in records:
            for key, value in row.items():
                if value is not None and (key not in result or (key == 'menus' and len(_list(value)) > len(_list(result[key])))):
                    result[key] = value
        return result

    for node in schema:
        if node.get('url') and _same_page(node['url'], base):
            return node, combine(r for r in embedded if _text(r['name']).casefold() == _text(node.get('name')).casefold())
    if len(schema) == 1 and not schema[0].get('url') and (
            not schema[0].get('@id') or _same_page(schema[0]['@id'], base)):
        return schema[0], {}
    if embedded and len({_text(row['name']).casefold() for row in embedded}) == 1:
        return {}, combine(embedded)
    return (None, None) if schema or embedded else ({}, {})


def _menu_groups(value, base):
    groups = {}
    for group in _list(value)[:15]:
        label = 'all'
        if isinstance(group, dict):
            label = _text(_field(group, 'title', 'name', 'label')).lower() or 'all'
        if not re.fullmatch(r'[\w -]{1,40}', label):
            continue
        pages = _list(_field(group, 'pages', 'content', 'images', 'image', 'url'))
        if not 0 < len(pages) <= 150:
            continue
        urls = [destination(_field(page, 'contentUrl', 'original', 'image', 'url', 'src'), base, image=True)
                for page in pages]
        if all(urls):
            groups.setdefault(label, []).extend(urls)
    return {label: list(dict.fromkeys(urls)) for label, urls in groups.items() if len(urls) <= 150}


_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
_CLOCK = r'(?:noon|midnight|(?:[01]?\d|2[0-3])(?::[0-5]\d)?\s*(?:am|pm)?)'
_RANGE = re.compile(rf'{_CLOCK}\s*(?:-|–|—|to)\s*{_CLOCK}', re.I)


def weekly_hours(rows):
    """Group identical time ranges. Never turn a live open/closed badge into hours."""
    schedule = {}
    for day, times in rows:
        day, times = _text(day).split('/')[-1].title(), _text(times)
        if not times:
            continue
        span = re.fullmatch(r'([A-Z][a-z]{2})[a-z]*\s*(?:-|–|—|To)\s*([A-Z][a-z]{2})[a-z]*', day)
        if span and all(d in _DAYS for d in span.groups()):
            first, last = (_DAYS.index(d) for d in span.groups())
            days = (_DAYS * 2)[first:first + (last - first) % 7 + 1]
        elif day in {'Daily', 'Everyday', 'Every Day'}:
            days = _DAYS
        else:
            days = ['Today' if day == 'Today' else day[:3]]
        if times.casefold() not in {'closed', 'open 24 hours', '24 hours'} and not all(
                _RANGE.fullmatch(t.strip()) for t in times.split(',')):
            continue
        for key in days:
            if key in (*_DAYS, 'Today') and times not in schedule.setdefault(key, []):
                schedule[key].append(times)
    if 'Today' in schedule:
        # Some lists replace one weekday with Today. Only infer it from a full week.
        missing = set(_DAYS) - schedule.keys()
        today = schedule.pop('Today')
        if len(missing) == 1:
            schedule[missing.pop()] = today
    groups = {}
    for day in _DAYS:
        if day in schedule:
            groups.setdefault(', '.join(schedule[day]), []).append(day)
    return _text(' · '.join(('Daily' if len(days) == 7 else ', '.join(days)) + ' ' + times
                           for times, days in groups.items()))


def _details(record):
    address = record.get('address') or _field(record.get('location'), 'address')
    if isinstance(address, dict):
        parts = [_text(address.get(k)) for k in ('streetAddress', 'addressLocality', 'addressRegion', 'postalCode')]
        if parts[0] and parts[1] and parts[1].split(',')[-1].strip() in parts[0]:
            parts[1] = ''
        components = (part.strip() for value in parts for part in value.split(','))
        address = ', '.join(dict.fromkeys(filter(None, components)))
    cuisines = _list(record.get('servesCuisine') or record.get('cuisines'))
    details = {'Venue': record.get('name'), 'Address': address,
               'Phone': _field(record, 'telephone', 'phone'),
               'Cuisines': ', '.join(filter(None, (_text(_field(c, 'name')) for c in cuisines))),
               'Opening hours': ', '.join(filter(None, map(_text, _list(record.get('openingHours')))))}
    cost = _text(record.get('cost_for_two') or record.get('priceRange'))
    if re.search(r'\bfor (?:two|2)\b', cost, re.I):
        details['Cost for two'] = cost
    rating = record.get('aggregateRating')
    if isinstance(rating, dict):
        score = _text(rating.get('ratingValue'))
        scale = _text(rating.get('bestRating', 5))
        if re.fullmatch(r'\d{1,3}(?:\.\d{1,3})?', score) and scale.isdigit() and 0 < float(score) <= int(scale) <= 100:
            details['Dining rating'] = f'{score} / {scale}'
    slots = []
    for hour in _list(record.get('openingHoursSpecification')):
        if not isinstance(hour, dict):
            continue
        start, end = _text(hour.get('opens')), _text(hour.get('closes'))
        if all(re.fullmatch(r'\d\d?:\d\d(?::\d\d)?', v) for v in (start, end)):
            slots.extend((day, f'{start[:5]}–{end[:5]}') for day in _list(hour.get('dayOfWeek')))
    if hours := weekly_hours(slots):
        details['Opening hours'] = hours
    return {key: _text(value) for key, value in details.items() if _text(value)}


def dining_promotions(entries):
    """Displayed payment promotions have different terms from a reservation discount."""
    result = []
    for entry in _list(entries)[:12]:
        if not isinstance(entry, dict):
            continue
        title, subtitle = _text(entry.get('title')), _text(entry.get('subtitle'))
        if not title or (entry.get('subtitle') and not subtitle):
            continue
        description = _text(' · '.join(filter(None, (title, subtitle))))
        if not description or re.search(r'\b(expired|unavailable|sold out)\b', description, re.I):
            continue
        if any(float(v) > 100 for v in re.findall(r'(\d+(?:\.\d+)?)\s*%', description)):
            continue
        item = {'description': description, 'checkAvailability': True, 'kind': 'dining'}
        if item not in result:
            result.append(item)
    return result[:6]


def _listing_text(text):
    """Recover only fields in a single venue overview, before nearby venues and navigation."""
    head = re.split(r'(?im)^#{1,5} (?:related to|nearby|similar restaurants|restaurants around|links discovered)\b', text[:16000])[0]
    names = re.findall(r'(?m)^# ([^\n]+)$', head)
    if len(names) != 1 or not _text(names[0]):
        return {}, []
    fields = {'Venue': _text(names[0])}
    lines = [line.strip() for line in head.splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if re.fullmatch(r'(?:#{1,5} )?(?:average cost|cost for two)', line, re.I) and i+1 < len(lines):
            cost = lines[i+1]
            if re.search(r'\bfor (?:two|2)\b', cost, re.I):
                if i+2 < len(lines) and re.match('exclusive|inclusive|without alcohol', lines[i+2], re.I):
                    cost += ' ' + lines[i+2]
                fields['Cost for two'] = _text(cost)
        if re.fullmatch(r'(?:#{1,5} )?cuisines', line, re.I) and i+1 < len(lines):
            fields['Cuisines'] = _text(', '.join(re.findall(r'\[([^\]]+)\]\(', lines[i+1])))
        if i and re.match(r'^(?:closed|open now)\s*[-–]?\s*(?:opens|closes) at', line, re.I):
            prior = lines[i-1]
            if prior.count(',') >= 2 and '[' not in prior and prior in lines[i+1:]:
                fields['Address'] = _text(prior)
        if re.fullmatch(r'Dining Ratings?', line, re.I) and i >= 2 and re.fullmatch(
                r'[0-5](?:\.\d)?', lines[i-2]) and re.fullmatch(r'[\d,]+', lines[i-1]):
            fields['Dining rating'] = f'{lines[i-2]} · {lines[i-1]} dining ratings'
        if phone := re.fullmatch(r'\[([+\d -]+)\]\(tel:\1\)', line):
            fields['Phone'] = _text(phone[1])
    promos = []
    block = re.search(r'(?ims)^#{1,4} Dining Offers\s*\n(.+?)(?=^#{1,3} (?:menu|about|reviews|photos)\b|\Z)', head)
    if block:
        for title, subtitle in re.findall(r'(?m)^#### ([^\n]+)\n+([^#\n][^\n]*)', block[1]):
            if re.search(r'\boff\b|scratch card|cashback|discount', title, re.I):
                promos.append({'title': title, 'subtitle': subtitle})
    return {k: v for k, v in fields.items() if v}, dining_promotions(promos)


def booking_offers(entries, *, booking_group=False, visible=''):
    """Use explicit table offers only. Keep the fee and eligibility with each discount."""
    offers = []
    for offer in _list(entries)[:40]:
        if not isinstance(offer, dict):
            continue
        name, body = _text(_field(offer, 'name', 'title')), _text(offer.get('description'))
        text = f'{name} {body}'.strip()
        if not booking_group and not re.search(r'book(?:ing| a table)|reservations?|reserve a table', text, re.I):
            continue
        if (not text or re.search(r'bank|credit card|cashback|sample|walk.in|not available|sold out', text, re.I)
                or any(float(p) > 100 for p in re.findall(r'(\d+(?:\.\d+)?)\s*%', text))):
            continue
        expires = _text(offer.get('validThrough') or offer.get('priceValidUntil'))
        starts = _text(offer.get('validFrom'))
        try:
            if (expires and date.fromisoformat(expires[:10]) < date.today()) or (starts and date.fromisoformat(starts[:10]) > date.today()):
                continue
        except ValueError:
            continue
        summary = body if (not name or name.casefold() in body.casefold()) else ' · '.join(filter(None, (name, body)))
        item = {'description': summary, 'validThrough': expires or None, 'checkAvailability': not expires}
        if re.search(r'\b(?:no (?:deals?|offers?)|no current deals?)\b', visible, re.I):
            percent = re.search(r'\b\d+(?:\.\d+)?%', summary)
            if not percent or not re.search(r'booking offer.{0,25}?' + re.escape(percent[0]), visible, re.I):
                item.pop('description')
            item['checkAvailability'] = True
        if item not in offers:
            offers.append(item)
        if len(offers) == 6:
            break
    return offers


def _photo_path(url):
    # Image resizing proxies often carry the file in a query parameter. Keep
    # the publisher's exact URL for fetching and for the numbered image map.
    parts = urlsplit(url)
    for key, value in parse_qsl(parts.query):
        if key in ('url', 'src', 'image'):
            try:
                path = urlsplit(value).path
            except ValueError:
                continue
            if _IMAGE.search(path):
                return path
    return parts.path


def _asset_hints(assets, base):
    from .service import public_source_asset

    hints, images, photos = {}, {}, []
    named = {}
    for item in [*assets.get('links', []), *assets.get('documents', []), *assets.get('images', [])]:
        if not public_source_asset(item) or _SKIP.search(str(item.get('section', ''))):
            continue
        label = _text(item.get('alt') or item.get('title'))
        target = destination(item.get('url'), base)
        if not target:
            continue
        if menu := _MENU.fullmatch(label):
            if destination(target, image=True):
                images.setdefault((menu[1] or 'all').lower(), []).append(target)
            elif target != base:
                hints.setdefault('menuUrl', target)
                if menu[1] and menu[1].lower() not in {'toggle', 'navigation', 'open', 'close', 'main'}:
                    named.setdefault(label, target)
        elif _BOOK.fullmatch(label) and not destination(target, image=True):
            hints.setdefault('bookingUrl', target)
        elif 'alt' in item and not item.get('destination_url'):
            path = _photo_path(target)
            if (_IMAGE.search(path) and not re.search(
                    r'logo|banner|menu|icon|offer|illustration|shape|divider|pattern|sprite|static.map|placeholder',
                    f'{path} {label}', re.I) and
                    (path.lower().endswith(('.jpg', '.jpeg', '.webp', '.avif')) or
                     re.search(r'food|dish|interior|ambience|restaurant|dining', label, re.I))):
                photos.append(target)
    if named:
        hints['menuLinks'] = dict(list(named.items())[:8])
    return hints, images, photos


def read_restaurant(html, base, assets, *, known=False, text=''):
    """Return a bounded record. A loose mention of a restaurant is insufficient."""
    base = destination(base)
    if not base:
        return {}
    html = html or b''
    if isinstance(html, bytes):
        html = html.decode('utf-8', errors='replace')
    if not known and not re.search(r'restaurant|cafe|café|barorpub|foodestablishment|bakery|servescuisine|cuisines|reserve a table|book a table|menus?\b', html[:6000000] + text[:4000], re.I):
        return {}
    soup = BeautifulSoup(html, 'html.parser') if len(html) <= 6000000 else BeautifulSoup('', 'html.parser')
    schema, state = _records(soup, base)
    if schema is None:
        return {}
    record = {**state, **schema}
    hints, images, fallback = _asset_hints(assets, base)
    main = soup.find('main') or soup.body
    visible = (main.get_text(' ', strip=True) if main else text)[:6000]
    if not record and not known:
        if not (re.search(r'\b(?:restaurant|bistro|café|cafe|bakery|pub|pizzeria|steakhouse|eatery)\b', visible, re.I)
                and (hints.get('menuUrl') or images)
                and (hints.get('bookingUrl') or re.search(r'\b(?:cuisines?|dining|opening hours|for two)\b', visible, re.I))
                and not _SKIP.search(visible)):
            return {}
        if title := soup.find('h1'):
            record['name'] = title.get_text(' ', strip=True)
    details = _details(record)
    text_offers = []
    if text.startswith('# ') and (known or not html) and not schema and not state:
        recovered, text_offers = _listing_text(text)
        details = {**recovered, **details}
    menus = record.get('menus') or record.get('hasMenu') or record.get('menu')
    groups = _menu_groups(menus, base)
    # Menu links and scanned pages can coexist, e.g. a lunch PDF and a drinks gallery.
    declared = {}
    for entry in _list(record.get('hasMenu') or record.get('menu') or menus)[:8]:
        raw = _field(entry, 'url', '@id')
        if not isinstance(raw, str) or not re.search(r'^(?:https://|/|\./|\.\./)|\.pdf$', raw, re.I):
            continue
        url = destination(raw, base)
        if not url or destination(url, image=True) or url == base or url in declared:
            continue
        label = _text(_field(entry, 'name', 'title', 'label')) if isinstance(entry, dict) else ''
        declared[url] = label[:60] or f'Menu {len(declared) + 1}'
    if declared:
        hints['menuUrl'] = next(iter(declared))
        if len(declared) > 1 or (groups and not known):
            links = hints.setdefault('menuLinks', {})
            for index, (url, label) in enumerate(declared.items(), 1):
                if url not in links.values():
                    links[label if label not in links else f'{label} {index}'] = url
    accepts = record.get('acceptsReservations', record.get('reservation_status'))
    if str(accepts).lower() == 'false':
        hints.pop('bookingUrl', None)
    else:
        for action in _list(record.get('potentialAction')):
            if isinstance(action, dict) and action.get('@type') == 'ReserveAction':
                target = _field(action.get('target'), 'urlTemplate', 'url')
                if isinstance(target, str) and '{' not in target and (booking := destination(target, base)):
                    hints['bookingUrl'] = booking
        if isinstance(accepts, str) and (booking := destination(accepts)):
            hints['bookingUrl'] = booking
        if str(accepts).lower() == 'true' or (main and any(_BOOK.fullmatch(b.get_text(' ', strip=True))
                for b in main.find_all('button', disabled=False))):
            hints['reservationAvailable'] = True
    photos = [destination(_field(v, 'contentUrl', 'url'), base, image=True)
              for v in _list(record.get('image') or record.get('images'))[:32]]
    photos = list(dict.fromkeys(filter(None, photos)))
    venue_photos = list(photos)
    if not known and len(photos) < 3 and not _SKIP.search(visible):
        seen = {_photo_path(p) for p in photos}
        for photo in fallback:
            if _photo_path(photo) not in seen:
                photos.append(photo)
                seen.add(_photo_path(photo))
            if len(photos) >= 16:
                break
    if not known:
        for asset in assets.get('images', []):
            if asset.get('url') in photos and re.search(
                    r'\b(food|drink|dish|dining|interior|terrace|ambience|patio|cuisine|restaurant)\b',
                    f"{asset.get('alt', '')} {asset.get('section', '')}", re.I):
                venue_photos.append(asset['url'])
    offers = booking_offers(record.get('makesOffer') or record.get('offers'), visible=visible)
    if main and not details.get('Opening hours'):
        # Visible weekday tables are common on independent venue pages.
        rows = [row.find_all(['th', 'td']) for row in main.find_all('tr', limit=100)]
        hours = weekly_hours((a.get_text(strip=True), b.get_text(' ', strip=True))
                             for row in rows if len(row) == 2 for a, b in [row])
        if hours:
            details['Opening hours'] = hours
    if main and not offers:
        for heading in main.find_all(['h2', 'h3', 'h4'], limit=60):
            if not re.fullmatch(r'(?:pre[- ]?)?(?:booking|reservation) (?:deals|offers)', heading.get_text(' ', strip=True), re.I):
                continue
            block = heading.find_next_sibling()
            if block and block.name in ('ul', 'ol', 'div'):
                offers = booking_offers([{'description': li.get_text(' ', strip=True)}
                                         for li in block.find_all('li', limit=12)], booking_group=True, visible=visible)
            if offers:
                break
    return {'details': details, 'menus': groups or ({} if known else images),
            'photos': photos, 'venuePhotos': list(dict.fromkeys(venue_photos)), 'offers': offers or text_offers, **hints}
