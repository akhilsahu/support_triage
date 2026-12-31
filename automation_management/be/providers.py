"""Only editorially selected public endpoints. Never fetch a user or model supplied URL."""
import hashlib
import re
from html import unescape

import httpx
from bs4 import BeautifulSoup

from . import travel

COMMONS = "https://commons.wikimedia.org/w/api.php"
SOURCES = {
    "travel": travel.LINKS,
    "photography": {"Featured photographs": COMMONS},
    "education": {
        "Python": "https://ocw.mit.edu/courses/6-0001-introduction-to-computer-science-and-programming-in-python-fall-2016/",
        "Linear algebra": "https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/",
        "Algorithms": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/",
    },
    "fitness": {
        "Physical activity": "https://www.who.int/news-room/fact-sheets/detail/physical-activity"
    },
}


def description_source(identity, seen):
    text = (identity.description or "").strip()
    if not text:
        return None
    item = dict(text=text, url=f"https://yullo.co/{identity.slug}", credit="Space description")
    return None if fingerprint(item) in seen else (item, None)


def source_url(kind, key):
    if key in SOURCES[kind]:
        return SOURCES[kind][key]
    # Accept additional course and fact sheet paths only. Redirects stay disabled.
    prefix = {
        "education": "https://ocw.mit.edu/courses/",
        "fitness": "https://www.who.int/news-room/fact-sheets/detail/",
    }.get(kind)
    if prefix and re.fullmatch(re.escape(prefix) + r"[a-z0-9-]{1,180}/?", key):
        return key.rstrip("/") + ("/" if kind == "education" else "")
    raise ValueError("Unknown source")


def fingerprint(item):
    return hashlib.sha256((item["url"] + "\n" + item["text"]).encode()).hexdigest()


async def fetch(client, url, **kwargs):
    async with client.stream("GET", url, **kwargs) as response:
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes():
            if len(data) + len(chunk) > 3_000_000:
                raise ValueError("Source too large")
            data.extend(chunk)
        return bytes(data)


def clean(value):
    if "<" not in value:
        return " ".join(unescape(value).split())
    return " ".join(BeautifulSoup(value, "html.parser").stripped_strings)


async def photos(client, seen):
    import json

    params = dict(
        action="query",
        generator="categorymembers",
        gcmtitle="Category:Featured pictures on Wikimedia Commons",
        gcmtype="file",
        gcmlimit=25,
        prop="imageinfo",
        iiprop="url|extmetadata|commonmetadata",
        iiurlwidth=800,
        format="json",
    )
    # Rotate through the large Commons category instead of exhausting its first page.
    params["gcmstartsortkeyprefix"] = (
        "Mountain" if len(seen) < 5 else chr(65 + (12 + len(seen) // 5 * 7) % 26)
    )
    for _ in range(3):
        result = json.loads(await fetch(client, COMMONS, params=params))
        for page in result["query"]["pages"].values():
            info = page["imageinfo"][0]
            camera = {
                v["name"]: str(v["value"])[:70]
                for v in info.get("commonmetadata", [])
                if v["name"] in {"Model", "ExposureTime", "FNumber", "FocalLength"}
            }
            if not {"Model", "ExposureTime"} <= camera.keys():
                continue
            meta = info["extmetadata"]
            image, url = info.get("thumburl", ""), info.get("descriptionurl", "")
            licence = meta.get("LicenseShortName", {}).get("value")
            if licence not in ("Public domain", "CC0") or not page["title"].lower().endswith(
                (".jpg", ".jpeg")
            ):
                continue
            if not re.match(
                r"https://(upload|thumb)\.wikimedia\.org/wikipedia/commons/", image
            ) or not url.startswith("https://commons.wikimedia.org/wiki/File:"):
                continue
            author = clean(meta.get("Artist", {}).get("value", ""))[:160]
            if not author:
                continue
            item = dict(
                url=url,
                image=image,
                credit=f"{author} · Wikimedia Commons · {licence}",
                text=page["title"]
                + " "
                + json.dumps(camera)
                + " "
                + clean(meta.get("ImageDescription", {}).get("value", ""))[:800],
            )
            if fingerprint(item) in seen:
                continue
            try:
                data = await fetch(client, image)
                if data.startswith(b"\xff\xd8\xff"):
                    return item, data
            except (httpx.HTTPError, ValueError):
                continue
        if "continue" not in result:
            break
        params.update(result["continue"])
    return None


async def lesson(client, key, course, used):
    gallery = "video-lectures" if key == "Linear algebra" else "lecture-videos"
    doc = BeautifulSoup(await fetch(client, f"{course}video_galleries/{gallery}/"), "html.parser")
    for link in doc.select("a.video-link[href]"):
        url = "https://ocw.mit.edu" + link["href"]
        if url in used or not re.fullmatch(re.escape(course) + r"resources/[a-zA-Z0-9_-]+/", url):
            continue
        page = BeautifulSoup(await fetch(client, url), "html.parser")
        description = page.select_one(".description")
        if description and len(description.get_text(strip=True)) >= 60:
            return dict(
                url=url,
                credit="MIT OpenCourseWare",
                text=" ".join(link.stripped_strings)[:140]
                + " — "
                + " ".join(description.stripped_strings)[:2000],
            )
    return None


async def discover(kind, sources, seen, used=frozenset()):
    async with httpx.AsyncClient(
        timeout=10, headers={"User-Agent": "YulloLensStories/1.0 (https://yullo.co)"}
    ) as client:
        if kind == "photography":
            return await photos(client, seen)
        failed = False
        for key in sources:
            url = source_url(kind, key)
            try:
                doc = BeautifulSoup(await fetch(client, url), "html.parser")
            except (ValueError, httpx.HTTPError):
                failed = True
                continue
            if kind == "travel":
                intro = doc.select_one(".nps-park-header__description")
                if not intro or len(intro.get_text(strip=True)) < 80:
                    failed = True
                    continue
                code = url.split("/")[-2]
                title, state, guide, credit = travel.PARKS[code]
                item = dict(
                    url=url,
                    credit=f"National Park Service · Photo: {credit}",
                    image=travel.IMAGES[code],
                    text=f"{title}, {state} — {clean(intro.get_text(' '))} {guide}",
                )
                if fingerprint(item) not in seen:
                    return item, (travel.PHOTOS / f"{code}.jpg").read_bytes()
                continue
            education = kind == "education"
            blocks = doc.select("#course-description" if education else ".sf-detail-body-wrapper p")
            texts = [" ".join(b.stripped_strings) for b in blocks]
            if not any(len(t) >= 100 for t in texts):
                failed = True
                continue
            for text in texts:
                if len(text) < 100:
                    continue
                item = dict(
                    url=url,
                    credit="MIT OpenCourseWare" if education else "World Health Organization",
                    text=key.rstrip("/").rsplit("/", 1)[-1] + " — " + text[:2400],
                )
                if fingerprint(item) not in seen:
                    return item, None
        if kind == "education":
            for key in sources:
                try:
                    item = await lesson(client, key, source_url(kind, key), used)
                    if item and fingerprint(item) not in seen:
                        return item, None
                except (ValueError, httpx.HTTPError):
                    failed = True
        if failed:
            raise ValueError("Unavailable source")
    return None
