"""First-open portfolio for personal websites with indexed image evidence."""
import asyncio
import re
from uuid import uuid5

from app.orchestra.ai.db_utils.source_loader import active_chunk_doc_id
from app.orchestra.ai.knowledge.vector_store import get_vector_store
from app.yullo.schemas.appearance_preview import AppearancePreviewSection
from app.yullo.services.sources.service import public_source_asset


async def website_gallery(space_id, images):
    cards, seen = [], set()
    for source in images.sources.values():
        meta = source.source_metadata or {}
        doc = active_chunk_doc_id(source)
        if source.item_type != "url" or not doc or not public_source_asset(meta) or meta.get("source_version") != source.source_version:
            continue
        assets = meta.get("assets") or {}
        if not public_source_asset(assets) or not assets.get("images"):
            continue
        rows = await asyncio.to_thread(get_vector_store().get_chunks_by_indices, str(space_id), doc, list(range(20)))
        for image in assets["images"]:
            if not public_source_asset(image) or image.get("instagram_kind"):
                continue
            url = image.get("url")
            asset = images.aliases.get(url)
            label = str(image.get("title") or image.get("alt") or image.get("caption") or "").strip()
            if not asset or url in seen or not label or re.search(
                r"\b(?:logo|icon|avatar|favicon|profile picture|spacer)\b|\.svg\b", f"{label} {url}", re.I
            ):
                continue
            index = image.get("chunk_index")
            row = next((r for r in rows if r["id"].rsplit(":", 1)[-1] == str(index)), None)
            if not row:
                row = next((r for r in rows if label.casefold() in r["text"].casefold()), None)
            if not row:
                continue
            seen.add(url)
            cards.append(dict(key=f"work:{uuid5(source.id, url)}", title=label[:120], source="grounded",
                              sourceChunks=[dict(sourceItemId=source.id, sourceVersion=source.source_version,
                                                 chunkId=row["id"])],
                              assetId=asset["id"], imageUrl=asset["preview_url"], automaticImage=True))
            if len(cards) == 12:
                break
        if len(cards) == 12:
            break
    if cards:
        return AppearancePreviewSection.model_validate(dict(type="portfolio", heading="Selected work", items=cards))
