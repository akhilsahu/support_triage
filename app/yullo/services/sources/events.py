"""Read a single schema.org event into an editable draft or indexed evidence."""
import json
import re
from datetime import datetime

from bs4 import BeautifulSoup

from app.yullo.schemas.spaces import QuickSpaceContext


def _text(value):
    if isinstance(value, dict):
        value = value.get('name')
    return ' '.join(value.split()) if isinstance(value, str) else ''


def _many(value):
    return value if isinstance(value, list) else [value]


def _events(markup):
    soup = BeautifulSoup(markup, 'html.parser')
    for script in soup.select('script[type="application/ld+json"]')[:60]:
        try:
            nodes = _many(json.loads(script.get_text()))
        except (ValueError, RecursionError):
            continue
        for root in nodes:
            if not isinstance(root, dict):
                continue
            for node in [root, *_many(root.get('@graph')), *_many(root.get('mainEntity'))]:
                if isinstance(node, dict) and any(str(t).endswith('Event') for t in _many(node.get('@type'))):
                    yield node


def event_draft(page, url):
    markup = getattr(page, 'original_html', None) or (page.raw_bytes if (page.filename or '').endswith(('.htm', '.html')) else b'')
    if not markup or b'Event' not in markup:
        return None
    records = list(_events(markup))
    if len(records) != 1:
        return None
    event = records[0]
    title = _text(event.get('name'))
    if not title or len(title) > 200 or str(event.get('eventStatus', '')).endswith(('EventCancelled', 'EventPostponed')):
        return None
    try:
        start = datetime.fromisoformat(str(event.get('startDate')))
        end = datetime.fromisoformat(str(event['endDate'])) if event.get('endDate') else None
        if not start.tzinfo or end and (not end.tzinfo or end <= start):
            return None
    except ValueError:
        return None
    location = event.get('location')
    if not isinstance(location, dict) or location.get('@type') == 'VirtualLocation':
        return None
    address = location.get('address')
    if isinstance(address, dict):
        street = _text(address.get('streetAddress'))
        complete = bool(street and _text(address.get('postalCode')) and _text(address['postalCode']) in street)
        address = street if complete else ', '.join(filter(None, [street, *(
            part for key in ('addressLocality', 'addressRegion', 'postalCode', 'addressCountry')
            if (part := _text(address.get(key))) and part.casefold() not in street.casefold()
        )]))
    place = ', '.join(filter(None, [_text(location), _text(address)]))
    if not place or len(place) > 300:
        return None

    details = []
    def add(key, label, value):
        if value and len(value) <= 300:
            details.append(dict(id=key, label=label, value=value))

    for key, label in [('performer', 'Performers'), ('inLanguage', 'Languages'), ('typicalAgeRange', 'Age range')]:
        add(key, label, ', '.join(filter(None, map(_text, _many(event.get(key))))))
    offer = event.get('offers')
    if isinstance(offer, dict) and re.fullmatch('[A-Z]{3}', str(offer.get('priceCurrency'))):
        low = str(offer.get('lowPrice', offer.get('price')))
        high = str(offer.get('highPrice', low))
        if all(re.fullmatch(r'\d{1,10}(?:\.\d{1,2})?', p) for p in (low, high)) and float(high) >= float(low):
            price = f'{low}–{high}' if low != high else ('from ' if 'lowPrice' in offer and 'highPrice' not in offer else '') + low
            add('price', 'Listed price', f"{offer['priceCurrency']} {price}")
    # Prefer the visible overview over stale promotional text embedded in markup.
    overview = ''
    for line in page.clean_text.splitlines():
        line = line.strip().replace('\\`', "'").strip('* ')
        if line.casefold() == title.casefold():
            overview = None
        elif overview is None and 60 <= len(line) <= 900 and not re.search(r'https?://|^#|<[^>]+>', line):
            overview = line
            break
    images = [i.get('url') if isinstance(i, dict) else i for i in _many(event.get('image'))]
    cover = next((i for i in images if isinstance(i, str) and i.startswith('https://')
                  and len(i) <= 2048 and i in page.clean_text), None)
    try:
        context = QuickSpaceContext(starts_at=start, ends_at=end, place=place, location_mode='physical',
                                    destination_url=url, subspace_fields={'details': details})
    except ValueError:
        return None
    return dict(name=title, description=overview or '', logo_url=cover, context=context)


def event_fields(draft):
    context = draft['context']
    return {'Event': draft['name'], 'Starts at': context.starts_at.isoformat(),
            **({'Ends at': context.ends_at.isoformat()} if context.ends_at else {}),
            'Venue': context.place, **{d.label: d.value for d in context.subspace_fields.details}}


def event_candidates(fields, text):
    lines = text.splitlines()
    for label, value in fields.items():
        quote = f"{fields['Event']} · {label}: {value}"
        if label != 'Event' and quote in lines:
            yield dict(subject=fields['Event'], label=label, value=value, evidence_excerpt=quote)

    # Only use a list introduced under the exact event title in this passage.
    if not lines or lines[0].strip().casefold() != fields['Event'].casefold():
        return
    for i, line in enumerate(lines):
        if line.strip().casefold().rstrip(':') not in ('event highlights', 'highlights', 'lineup'):
            continue
        for entry in lines[i + 1:]:
            value = entry.strip().lstrip('•- ').strip()
            if not value:
                continue
            if len(value) > 120 or ':' in value or value.casefold() in ('read more', 'book now', 'terms and conditions'):
                break
            yield dict(subject=fields['Event'], label=line.strip().rstrip(':'), value=value,
                       subject_evidence_excerpt=lines[0], evidence_excerpt=entry.strip())
        break
