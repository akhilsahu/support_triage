"""Creator avatar defaults from public profile pages, never post thumbnails."""
import asyncio
import base64
import io
import logging
import re
from urllib.parse import urlsplit

from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
from app.yullo.services.sources.resources import _source_query
from app.yullo.services.sources.service import public_source_asset

logger = logging.getLogger(__name__)


def profile_photo(locator, assets):
    """Require a profile route and the provider's own avatar CDN."""
    try:
        page = urlsplit(locator or "")
        host = (page.hostname or "").removeprefix("www.").removeprefix("m.")
        path = page.path.strip("/")
        url = assets.get("preview_image_url")
        if host == "instagram.com":
            from app.orchestra.ai.ingestion.scraper.instagram import profile_name
            if not profile_name(locator):
                return None
            url = assets.get("profile_pic_url") or url
        if not isinstance(url, str):
            return None
        image = urlsplit(url)
        if image.scheme != "https" or image.username is not None or image.port not in (None, 443):
            return None
        cdn = image.hostname or ""
    except (TypeError, ValueError):
        return None
    if host == "instagram.com" and cdn.endswith((".cdninstagram.com", ".fbcdn.net")):
        if assets.get("profile_pic_url") or re.search(r"/t\d+\.\d+-19/", image.path):
            return url
    if host in ("x.com", "twitter.com") and re.fullmatch(r"\w{1,15}", path, re.ASCII):
        if cdn == "pbs.twimg.com" and image.path.startswith("/profile_images/"):
            return url
    if host == "youtube.com" and re.fullmatch(r"(?:@|channel/|user/|c/)[^/]+", path):
        if cdn in ("yt3.googleusercontent.com", "yt3.ggpht.com"):
            return url
    if host == "facebook.com" and re.fullmatch(r"[\w.\-]+", path):
        if cdn.endswith(".fbcdn.net") and re.search(r"/t\d+\.\d+-1/", image.path):
            return url
    return None


async def capture_avatar(locator, assets):
    """Keep a small local copy so signed profile photo links can expire."""
    from PIL import Image, ImageOps
    from app.orchestra.ai.config import get_scraper_config
    from app.orchestra.ai.ingestion.scraper.providers import _stream_fetch

    url = profile_photo(locator, assets)
    if not url:
        return

    def thumbnail(raw):
        with Image.open(io.BytesIO(raw)) as image:
            if min(image.size) < 48 or max(image.size) > 4096 or image.width != image.height:
                return None
            image.thumbnail((320, 320))
            output = io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=88)
            return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")

    try:
        async with asyncio.timeout(3):
            raw, _, mime, _ = await _stream_fetch(url, {**get_scraper_config("quick"), "allow_private_hosts": False},
                                                 max_bytes=2_000_000)
            if mime.lower().startswith("image/"):
                assets["profile_thumbnail"] = await asyncio.to_thread(thumbnail, raw)
    except Exception as exc:
        logger.info("yullo.avatar.unavailable", extra={"error_type": type(exc).__name__})


async def space_logo(db, space, purpose):
    # An empty string is an explicit removal. Only an unset logo inherits a photo.
    if space.logo_url is not None or purpose != "creator" or space.product != "yullo":
        return space.logo_url
    from app.models.knowledge_base import KnowledgeBaseItem
    sources = await db.scalars(_source_query(space.id).where(KnowledgeBaseItem.item_type == "url")
                               .order_by(KnowledgeBaseItem.created_at, KnowledgeBaseItem.id))
    candidates = {}
    for source in sources:
        meta = source.source_metadata or {}
        assets = meta.get("assets") or {}
        if (not active_chunk_doc_id(source) or meta.get("source_version") != source.source_version
                or not public_source_asset(meta) or not public_source_asset(assets)):
            continue
        url = profile_photo(source.source_locator, assets)
        if not url:
            continue
        photo = assets.get("profile_thumbnail", url)
        if not photo:
            continue
        handle = urlsplit(source.source_locator).path.rstrip("/").split("/")[-1].lstrip("@").casefold()
        if handle in {(space.slug or "").casefold(), (space.display_name or "").lstrip("@").casefold()}:
            return photo
        candidates[handle] = photo
    return next(iter(candidates.values())) if len(candidates) == 1 else None
