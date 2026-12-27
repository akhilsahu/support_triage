"""Select venue photos from the imported EazyDiner listing inventory."""
import re

_LISTING = re.compile(
    r"(https://www\.eazydiner\.com/[a-z0-9-]+/[a-z0-9-]+-(\d+))(?:/(?:menu|photos|reviews))?/?",
    re.I,
)


def venue_listing(url):
    return _LISTING.fullmatch(re.split(r"[?#]", url, maxsplit=1)[0])


def venue_photos(match, assets, *, visible):
    """Match the listing's own photo directory, excluding menus, icons and nearby venues."""
    pattern = re.compile(
        rf"https://dt4l9bx31tioh\.cloudfront\.net/eazymedia/restaurant/{match[2]}/restaurant[\w-]+\.(?:jpe?g|png|webp)",
        re.I,
    )
    photos = {}
    for image in assets.get("images") or []:
        if visible(image):
            url = image.get("url")
            original = url.partition("?")[0] if isinstance(url, str) else ""
            if pattern.fullmatch(original):
                photos.setdefault(original, original)
    return list(photos.values())[:12]


def indexed_details(text, original):
    """Read public listing labels from older indexed pages."""
    if cost := re.search(r'₹\s*[\d,]+(?:\.\d{1,2})?\s+for two approx\.', text, re.I):
        yield 'featured', 'cost', 'Approximate cost for two', cost[0]
    if rating := re.search(r'(?m)^([0-5](?:\.\d)?)\s*\n\s*([\d,]+)\s+ratings?\s*$', original, re.I):
        yield 'featured', 'rating', 'Dining rating', f'{rating[1]} · {rating[2]} ratings'
    if cuisine := re.search(r'\bmain cuisine served at .+? (?:are|is) ([^.]+)', text, re.I):
        yield 'featured', 'cuisines', 'Cuisines', cuisine[1][:240]
    if hours := re.search(r'\boperational timings are (.{5,100}?)(?:\.|$)', text, re.I):
        yield 'location', 'hours', 'Opening hours', hours[1]
