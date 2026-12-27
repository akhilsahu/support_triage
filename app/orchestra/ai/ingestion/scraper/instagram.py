"""Read the media that Instagram includes in its public, unauthenticated embeds."""
import asyncio
import json
import re
from urllib.parse import urlsplit

from .base import ScrapeError
from .registry import fetch_url


def profile_name(url):
    parsed = urlsplit(url)
    name = parsed.path.strip("/")
    if (parsed.hostname in {"instagram.com", "www.instagram.com"}
            and re.fullmatch(r"[a-zA-Z0-9._]{1,30}", name)
            and name.lower() not in {"p", "reel", "reels", "tv", "explore", "accounts", "direct", "stories"}):
        return name


def _payload(raw):
    text = raw.decode("utf-8", errors="replace")
    marker = re.search(r'"contextJSON"\s*:\s*', text)
    if marker:
        try:
            encoded, _ = json.JSONDecoder().raw_decode(text, marker.end())
            result = json.loads(encoded)
            if isinstance(result, dict):
                return result
        except (ValueError, TypeError):
            pass
    return {}


def _media_url(url):
    if isinstance(url, str):
        parts = urlsplit(url)
        if parts.scheme == "https" and (parts.hostname or "").endswith((".cdninstagram.com", ".fbcdn.net")):
            return url


async def public_profile_posts(username, *, profile=None):
    base = "https://www.instagram.com"
    page = await fetch_url(f"{base}/{username}/embed/")
    context = _payload(page.raw).get("context") or {}
    if (context.get("username") or "").casefold() != username.casefold():
        return []
    posts = {}
    if profile is not None and not context.get("is_private") and not context.get("is_unpublished"):
        profile["profile_pic_url"] = _media_url(context.get("profile_pic_url"))
        profile["biography"] = context.get("biography") if isinstance(context.get("biography"), str) else ""
        profile["links"] = [{"url": link["url"], "title": link.get("title") or ""}
                            for link in (context.get("bio_links") or []) if isinstance(link, dict) and isinstance(link.get("url"), str)]
        if isinstance(context.get("external_url"), str):
            profile["links"].append({"url": context["external_url"], "title": ""})
    for entry in (context.get("graphql_media") or [])[:12]:
        node = entry.get("shortcode_media") or {}
        owner = node.get("owner") or {}
        code = node.get("shortcode") or ""
        poster = _media_url(node.get("display_url"))
        if (not poster or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", code)
                or (owner.get("username") or "").casefold() != username.casefold()
                or owner.get("is_private") or owner.get("is_unpublished") or node.get("media_overlay_info")
                or (node.get("sharing_friction_info") or {}).get("should_have_sharing_friction")):
            continue
        edges = (node.get("edge_media_to_caption") or {}).get("edges") or []
        caption = (edges[0]["node"].get("text") or "").strip() if edges else ""
        kind = "reel" if node.get("is_video") else "p"
        link = f"{base}/{kind}/{code}/"
        posts[code] = dict(url=poster, title=caption[:120] or f"@{username} · {code}",
                           caption=caption[:1500], destination_url=link, instagram_kind=kind)
    slots = asyncio.Semaphore(3)

    async def attach_video(code, post):
        async with slots:
            try:
                page = await fetch_url(post["destination_url"] + "embed/")
                node = (_payload(page.raw).get("gql_data") or {}).get("shortcode_media") or {}
                if node.get("shortcode") == code and not node.get("media_overlay_info"):
                    post["video_url"] = _media_url(node.get("video_url"))
            except ScrapeError:
                pass  # The post and its poster remain useful independently.
    await asyncio.gather(*(attach_video(code, post) for code, post in posts.items() if post["instagram_kind"] == "reel"))
    return list(posts.values())
