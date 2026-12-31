"""Generate Yullo's public sitemap from the current publication and discovery state."""

import logging
from collections.abc import Iterable
from xml.etree import ElementTree

from sqlalchemy import Text, cast, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.yullo.services.spaces.directory import discoverable_spaces, live_spaces
from app.yullo.services.spaces.hierarchy import MAX_BRANCH_DEPTH

logger = logging.getLogger(__name__)

SITE = "https://yullo.co"
PROFILES_PER_FILE = 10_000
MAX_PROFILE_FILES = 49_999  # One entry in the index is reserved for the static pages.


def _profile_paths():
    # Resolve live_branch_path in one database snapshot for all listed profiles.
    # Only the leaf opts in. An ancestor contributes a path segment, never an
    # independent listing unless it has opted in too.
    valid_handle = (
        Space.slug.regexp_match("^[a-z0-9_-]{3,50}$"),
        ~Space.slug.startswith("draft-"),
        Space.slug.not_in(settings.RESERVED_SLUGS),
    )
    branches = discoverable_spaces(
        Space.id, Space.owner_user_id, YulloSpace.published_at, YulloSpace.parent_space_id,
        cast(literal("/") + Space.slug, Text).label("path"), literal(1).label("depth"),
    ).where(Space.owner_user_id.is_not(None), *valid_handle).cte("branches", recursive=True)
    parent = live_spaces(
        branches.c.id, branches.c.owner_user_id, branches.c.published_at,
        YulloSpace.parent_space_id, cast(literal("/") + Space.slug + branches.c.path, Text),
        branches.c.depth + 1,
    ).join(branches, Space.id == branches.c.parent_space_id).where(
        Space.owner_user_id == branches.c.owner_user_id,
        branches.c.depth < MAX_BRANCH_DEPTH,
        *valid_handle,
    )
    branches = branches.union_all(parent)
    # A cycle, missing/private parent or cross-owner link can never reach a root.
    return select(branches.c.id, branches.c.published_at, branches.c.path).where(
        branches.c.parent_space_id.is_(None),
        branches.c.path != "/yullo",
        ~branches.c.path.startswith("/yullo/"),
        ~branches.c.path.startswith("/support247/"),
    ).subquery()


def _xml(paths: Iterable[str], *, index: bool = False) -> bytes:
    root = ElementTree.Element(
        "sitemapindex" if index else "urlset",
        xmlns="http://www.sitemaps.org/schemas/sitemap/0.9",
    )
    for path in paths:
        entry = ElementTree.SubElement(root, "sitemap" if index else "url")
        ElementTree.SubElement(entry, "loc").text = SITE + path
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


async def sitemap_index(db: AsyncSession) -> bytes:
    total = await db.scalar(select(func.count()).select_from(_profile_paths()))
    files = (total + PROFILES_PER_FILE - 1) // PROFILES_PER_FILE
    if files > MAX_PROFILE_FILES:
        raise OverflowError("Yullo requires another sitemap index")
    logger.info("yullo.sitemap.index", extra={"profile_count": total, "file_count": files})
    return _xml(
        ["/sitemap-pages.xml", *(f"/sitemap-profiles-{i}.xml" for i in range(1, files + 1))],
        index=True,
    )


async def profile_sitemap(db: AsyncSession, page: int) -> bytes | None:
    profiles = _profile_paths()
    # Append new publications at the end. UUID breaks ties for simultaneous publishes.
    paths = (await db.scalars(
        select(profiles.c.path)
        .order_by(profiles.c.published_at.asc().nulls_first(), profiles.c.id)
        .offset((page - 1) * PROFILES_PER_FILE)
        .limit(PROFILES_PER_FILE)
    )).all()
    logger.info("yullo.sitemap.profiles", extra={"page": page, "profile_count": len(paths)})
    return _xml(paths) if paths else None
