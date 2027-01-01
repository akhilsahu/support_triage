"""Resolve manual appearance items against the current Space on save and on public reads."""

from fastapi import HTTPException
from sqlalchemy import select

from app.orchestra.ai.appearance_preview.asset_persistence import list_source_extracted_assets
from app.yullo.models.appearance_asset import YulloAppearanceAsset
from app.yullo.schemas.appearance import (
    CustomSection,
    SectionCollection,
    SectionImage,
    SectionPage,
    SectionText,
)
from app.yullo.services.spaces.hierarchy import public_subspace_cards


async def resolve_section_items(db, space, extension, sections: list[CustomSection], *, publishing: bool):
    # Hidden sections stay in owner settings. They do not grant public file access.
    included = [section for section in sections if publishing or section.visible]
    items = [item for section in included for item in section.items]
    images = {item.asset_id for item in items if isinstance(item, SectionImage)}
    children = {item.space_id for item in items if isinstance(item, SectionPage)}
    pages = await public_subspace_cards(db, space, extension, selected_ids=children) if children else []
    page_ids = {page.id for page in pages}
    assets = {}
    if images:
        query = select(YulloAppearanceAsset.id, YulloAppearanceAsset.alt_text).where(
            YulloAppearanceAsset.space_id == space.id,
            YulloAppearanceAsset.status == "active",
            YulloAppearanceAsset.id.in_(images),
        )
        if publishing:
            query = query.with_for_update()
        assets = {
            key: {"id": str(key), "url": f"/api/v1/yullo/public/assets/{key}", "altText": alt}
            for key, alt in await db.execute(query)
        }
        # Like the cover picker, resolve source photos again when visibility changes.
        missing = images - assets.keys()
        if missing:
            for image in await list_source_extracted_assets(db, space_id=space.id, public_only=True):
                if image.id in missing:
                    assets[image.id] = {"id": str(image.id), "url": image.url, "altText": image.alt_text}

    if publishing and (images != assets.keys() or children != page_ids):
        raise HTTPException(422, "Remove unavailable images or Subspaces from your custom sections and try again.")

    # A child can become private or move after publication. Never return its stale ID.
    # Resolve collections before grid links, regardless of their order on the page.
    available = {}
    for section in included:
        visible = [
            item for item in section.items
            if (not isinstance(item, SectionImage) or item.asset_id in assets)
            and (not isinstance(item, SectionPage) or item.space_id in page_ids)
            and (not isinstance(item, SectionText) or item.text.strip())
        ]
        if visible:
            available[section.id] = visible
    resolved = []
    for section in included:
        visible = [
            item for item in available.get(section.id, [])
            if not isinstance(item, SectionCollection) or item.section_id in available
        ]
        if not visible:
            continue
        grid = section.grid
        if grid:
            ids = {item.id for item in visible}
            grid = grid.model_copy(update={"cells": {i: cell for i, cell in grid.cells.items() if cell in ids}})
        resolved.append(section.model_copy(update={"items": visible, "grid": grid}))
    return resolved, pages, list(assets.values())
