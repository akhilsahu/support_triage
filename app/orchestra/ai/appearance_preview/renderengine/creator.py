"""Creator identity defaults from the current Space's active profile."""
import re

from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
from app.yullo.services.sources.resources import _source_query
from app.yullo.services.sources.service import public_source_asset


async def creator_bio(db, space_id):
    sources = await db.scalars(_source_query(space_id))
    for source in sources:
        meta = source.source_metadata or {}
        if source.item_type != "url" or not active_chunk_doc_id(source) or not public_source_asset(meta):
            continue
        assets = meta.get("assets") or {}
        if meta.get("source_version") != source.source_version or not public_source_asset(assets):
            continue
        text = assets.get("biography") or assets.get("description")
        if isinstance(text, str):
            bio = re.sub(r"https?://\S+", "", text).strip()
            if bio and not re.match(r"(log in|sign up|login)", bio, re.I):
                return bio[:300]
    return ""
