"""Collect explicit appointment links from public profiles and personal sites."""
import re
from urllib.parse import parse_qs, urlsplit

from app.yullo.services.entities.extraction import validate_entity_candidate
from app.yullo.services.sources.service import public_source_asset

_ACTION = re.compile(r"\b(?:book|schedule|reserve) (?:a |an |your |free |quick |discovery |intro )*(?:call|session|appointment|consultation|meeting|shoot|class)\b", re.I)
_CALENDARS = {"cal.com", "calendly.com", "calendar.app.google", "savvycal.com"}


def profile_bookings(assets):
    if not public_source_asset(assets):
        return []
    bio = assets.get("biography") or assets.get("description") or ""
    links = list(assets.get("links") or [])
    if isinstance(bio, str):
        links.extend({"url": url.rstrip(".,)")} for url in re.findall(r'https://[^\s<>"]+', bio))
    candidates, seen = [], set()
    for link in links:
        if not public_source_asset(link):
            continue
        url = link.get("url")
        if not isinstance(url, str):
            continue
        try:
            parts = urlsplit(url)
            if parts.hostname in {"l.instagram.com", "l.facebook.com"}:
                url = parse_qs(parts.query).get("u", [""])[0]
                parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.port not in (443, None):
                continue
        except ValueError:
            continue
        host = parts.hostname.removeprefix("www.")
        path = parts.path.strip("/")
        title = " ".join(str(link.get("title") or "").split())
        calendar = host in _CALENDARS and path and path.split("/")[0] not in {"pricing", "login", "signup", "help", "blog"}
        if not calendar and not _ACTION.search(title):
            continue
        key = url.rstrip("/")
        if key in seen:
            continue
        excerpt = f"{title} {url}".strip()
        candidate = validate_entity_candidate({
            "entity_type": "action", "payload_json": {"kind": "booking", "destination_url": url,
                "label": title if _ACTION.search(title) and len(title) <= 60 else "Book a time"},
            "evidence_locators": [{"evidence_excerpt": excerpt}],
        }, excerpt)
        if candidate:
            candidates.append(candidate)
            seen.add(key)
        if len(candidates) == 6:
            break
    return candidates


def prepare_profile_html(raw, assets):
    """Retain explicit project captions that HTML article readers omit."""
    from bs4 import BeautifulSoup

    dom = BeautifulSoup(raw, "html.parser")
    description = dom.find("meta", attrs={"name": "description"})
    if description and not assets.get("biography"):
        assets["biography"] = str(description.get("content") or "").strip()[:300]
    titles = []
    for image in assets.get("images") or []:
        if not public_source_asset(image) or not image.get("destination_url"):
            continue
        title = str(image.get("title") or "").strip()
        if 3 <= len(title) <= 120 and title not in titles and not re.search(r"\b(logo|icon|avatar)\b", title, re.I):
            titles.append(title)
        if len(titles) == 12:
            break
    if not titles:
        return raw
    block = dom.new_tag("p")
    block.string = "Linked images — " + " · ".join(titles)
    (dom.find("main") or dom.body or dom).append(block)
    return dom.encode("utf-8")
