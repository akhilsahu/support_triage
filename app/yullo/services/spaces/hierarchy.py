"""Space hierarchy and explicitly shared public direct-child listings."""
import logging
import uuid
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select, update, text, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.models.space import Space
from app.models.user import User
from app.models.yullo_config import YulloConfig
from app.models.yullo_space import YulloSpace
from app.yullo.schemas.spaces import HierarchyPatch, HierarchySpace, SpaceType, resolve_space_type, saved_type_label

logger = logging.getLogger(__name__)
MAX_BRANCH_DEPTH = 20


async def lock_hierarchy(db: AsyncSession, user_id: uuid.UUID) -> None:
    # One owner lock serializes create, move and delete, including inverse moves.
    owner = await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    if owner is None:
        raise HTTPException(404, "Account not found")


async def require_parent(db: AsyncSession, user_id: uuid.UUID, parent_id: uuid.UUID) -> None:
    parent = await db.scalar(select(Space.id).join(YulloSpace, YulloSpace.space_id == Space.id).where(
        Space.id == parent_id, Space.owner_user_id == user_id,
        Space.product == "yullo", Space.active.is_(True), Space.status != "archived",
    ))
    if parent is None:
        raise HTTPException(404, "Parent Space not available")


async def mark_managed(db: AsyncSession, space_id: uuid.UUID) -> None:
    # Once a Space joins a hierarchy it is managed by ID, even after detaching.
    # Global onboarding must not select or reset either end of a private link.
    await db.execute(update(Space).where(Space.id == space_id).values(current_step="managed"))
    await db.execute(update(YulloSpace).where(YulloSpace.space_id == space_id).values(onboarding_step="managed"))


async def read_hierarchy(db: AsyncSession, user_id: uuid.UUID, *, details_for: uuid.UUID | None = None) -> list[HierarchySpace]:
    rows = (await db.execute(select(Space, YulloSpace, YulloConfig).join(
        YulloSpace, YulloSpace.space_id == Space.id,
    ).outerjoin(YulloConfig, YulloConfig.space_id == Space.id).where(Space.owner_user_id == user_id, Space.product == "yullo").order_by(
        Space.display_name, Space.id,
    ))).all()
    owned = {space.id for space, _, _ in rows}
    nodes = [HierarchySpace(
        id=space.id, name=space.display_name, slug=space.slug,
        # Do not disclose a foreign parent reference if legacy data is inconsistent.
        parent_space_id=config.parent_space_id if config.parent_space_id in owned else None,
        space_type=config.space_type, type_label=saved_type_label(config.space_type, settings.settings if settings else None), revision=config.hierarchy_revision,
        status=space.status, active=space.active,
    ) for space, config, settings in rows]
    if details_for is not None:
        if details_for not in owned:
            raise HTTPException(404, "Space not found")
        from app.models.yullo_space_entity import YulloSpaceEntity
        from app.yullo.services.spaces.quick_context import read_saved_event_context
        children = [node for node in nodes if node.parent_space_id == details_for]
        child_ids = [node.id for node in children]
        records = list((await db.scalars(select(YulloSpaceEntity).where(
            YulloSpaceEntity.space_id.in_(child_ids), YulloSpaceEntity.is_active.is_(True),
            YulloSpaceEntity.review_status.in_(("owner_confirmed", "source_authoritative")),
            YulloSpaceEntity.entity_type.in_(("event", "location")),
        ))).all()) if child_ids else []
        spaces = {space.id: space for space, _, _ in rows}
        for node in children:
            node.logo_url = spaces[node.id].logo_url
            if node.space_type != SpaceType.event:
                continue
            events = [record for record in records if record.space_id == node.id and record.entity_type == "event"]
            event = next((record for record in events if record.identity_key == "space-event"), None)
            if event is None:
                matches = [record for record in events if record.payload_json.get("title") == node.name]
                event = matches[0] if len(matches) == 1 else None
            payload = event.payload_json if event else {}
            venue = next((record for record in records if record.space_id == node.id and record.entity_type == "location"
                          and (str(record.id) == payload.get("location_entity_id") or record.identity_key == "event-venue")), None)
            saved = await read_saved_event_context(db, node.id) if not event or not venue else None
            node.starts_at = payload.get("starts_at") or (saved.starts_at.isoformat() if saved and saved.starts_at else None)
            node.location_label = ("Online / Remote" if venue.payload_json.get("is_remote") else venue.payload_json.get("address")) if venue else (
                "Online / Remote" if saved and saved.location_mode == "online" else saved.place if saved else None)
    return nodes


async def update_hierarchy(
    db: AsyncSession, user_id: uuid.UUID, space_id: uuid.UUID, patch: HierarchyPatch,
) -> HierarchySpace:
    await lock_hierarchy(db, user_id)
    nodes = {node.id: node for node in await read_hierarchy(db, user_id)}
    current = nodes.get(space_id)
    if current is None:
        raise HTTPException(404, "Space not found")
    await db.scalar(select(Space.id).where(Space.id == space_id, Space.owner_user_id == user_id, Space.product == "yullo").with_for_update())
    config = await db.scalar(select(YulloSpace).where(YulloSpace.space_id == space_id).with_for_update())
    if config.hierarchy_revision != patch.expected_revision:
        logger.info("yullo.hierarchy.rejected", extra={"space_id": str(space_id), "reason": "stale_revision"})
        raise HTTPException(409, "This Space changed. Refresh and try again.")

    parent_id = patch.parent_space_id if "parent_space_id" in patch.model_fields_set else config.parent_space_id
    if parent_id is not None:
        await require_parent(db, user_id, parent_id)
        if current.status == "archived" or not current.active:
            raise HTTPException(422, "Only active Spaces can be linked")
        seen = {space_id}
        cursor = parent_id
        while cursor is not None:
            if cursor in seen:
                logger.info("yullo.hierarchy.rejected", extra={"space_id": str(space_id), "reason": "cycle"})
                raise HTTPException(422, "A Space cannot be inside itself or one of its subspaces")
            seen.add(cursor)
            node = nodes.get(cursor)
            if node is None:
                raise HTTPException(404, "Parent Space not available")
            cursor = node.parent_space_id

    classification_changed = patch.space_type is not None or "type_label" in patch.model_fields_set
    space_type = config.space_type
    label = current.type_label
    if classification_changed:
        try:
            kind, label = resolve_space_type(patch.space_type or config.space_type, patch.type_label)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        space_type = kind.value
    if patch.type_label and parent_id is None:
        raise HTTPException(422, "Custom types are available for subspaces")
    label_changed = classification_changed and label != current.type_label
    if config.parent_space_id != parent_id or config.space_type != space_type or label_changed:
        if config.parent_space_id != parent_id or config.space_type != space_type:
            from app.yullo.services.spaces.beacon import pause_branch_beacons
            await pause_branch_beacons(db, space_id)
        if parent_id is not None:
            await mark_managed(db, space_id)
            await mark_managed(db, parent_id)
        config.parent_space_id = parent_id
        config.space_type = space_type
        if classification_changed:
            settings_row = await db.scalar(select(YulloConfig).where(YulloConfig.space_id == space_id).with_for_update())
            if settings_row is None:
                raise HTTPException(409, "Complete this Space's setup before changing its type")
            settings = dict(settings_row.settings or {})
            settings["identity"] = {**(settings.get("identity") or {}), "type_label": label}
            settings_row.settings = settings
            from app.yullo.services.persistence.common import finalize_space_mutation
            await finalize_space_mutation(db, user_id=user_id, space_id=space_id,
                public_content_changed=True, operation_key="subspace.type.update")
        config.hierarchy_revision += 1
        await db.commit()
        logger.info("yullo.hierarchy.updated", extra={"space_id": str(space_id), "revision": config.hierarchy_revision})
    return current.model_copy(update={
        "parent_space_id": parent_id, "space_type": SpaceType(space_type), "type_label": label, "revision": config.hierarchy_revision,
    })


async def require_no_children(db: AsyncSession, space_id: uuid.UUID) -> None:
    child = await db.scalar(select(YulloSpace.space_id).where(YulloSpace.parent_space_id == space_id).limit(1))
    if child is not None:
        raise HTTPException(409, "Detach subspaces before archiving or deleting this Space.")


EventTimeframe = Literal["all", "upcoming", "past"]
EventWindow = Literal["today", "24_hours", "week", "month", "year"]
EventSort = Literal["date_asc", "date_desc", "created_desc"]


def _event_window_end(now, window):
    from calendar import monthrange
    from datetime import timedelta

    if window in ("24_hours", "week"):
        return now + timedelta(days=1 if window == "24_hours" else 7)
    year, month = (now.year + 1, now.month) if window == "year" else (now.year + now.month // 12, now.month % 12 + 1)
    return now.replace(year=year, month=month, day=min(now.day, monthrange(year, month)[1]))


def _event_timestamp(raw):
    from datetime import datetime

    try:
        value = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return value if value.tzinfo is not None else None
    except ValueError:
        return None


def _live_child_of(parent):
    return and_(
        YulloSpace.parent_space_id == parent.id,
        Space.owner_user_id == parent.owner_user_id, Space.product == "yullo",
        Space.active.is_(True), Space.status == "live", YulloSpace.lifecycle_status == "live",
    )


async def public_subspace_cards(db, space, extension, *, for_sections=False, selected_ids=None):
    """Direct public links only. Events and posts have independent visibility controls."""
    from app.yullo.schemas.appearance import SubspaceCard

    if extension.parent_space_id is not None or not space.owner_user_id:
        return []
    path = await live_branch_path(db, space, extension)
    if not path:
        return []
    label = YulloConfig.settings["identity"]["type_label"].as_string()
    query = (
        select(Space.id, Space.display_name, Space.slug, Space.logo_url, YulloSpace.space_type, label)
        .select_from(Space).join(YulloSpace, YulloSpace.space_id == Space.id)
        .outerjoin(YulloConfig, YulloConfig.space_id == Space.id)
        .where(_live_child_of(space), YulloSpace.space_type.notin_([SpaceType.event, SpaceType.posting]))
        .order_by(YulloSpace.published_at.desc().nulls_last(), Space.created_at.desc(), Space.id)
    )
    if selected_ids is not None:
        query = query.where(Space.id.in_(selected_ids))
    elif not for_sections:
        query = query.limit(12)
    rows = await db.execute(query)
    return [
        SubspaceCard(id=child_id, title=title, url=f"{path}/{slug}", image_url=image, label=custom or saved_type_label(kind))
        for child_id, title, slug, image, kind, custom in rows if slug
    ]


async def recent_public_posts(db, space, extension):
    """Read only public card fields at display time, never snapshot posts into a design."""
    from app.yullo.schemas.appearance import RecentPost

    if extension.parent_space_id is not None:
        return []
    path = await live_branch_path(db, space, extension)
    if not path:
        return []
    description = YulloConfig.settings["identity"]["description"].as_string()
    rows = await db.execute(
        select(Space.id, Space.display_name, Space.slug, Space.logo_url, YulloSpace.published_at, func.left(description, 200))
        .select_from(Space).join(YulloSpace, YulloSpace.space_id == Space.id)
        .outerjoin(YulloConfig, YulloConfig.space_id == Space.id)
        .where(_live_child_of(space), YulloSpace.space_type == SpaceType.posting)
        .order_by(YulloSpace.published_at.desc().nulls_last(), Space.created_at.desc(), Space.id)
        .limit(10)
    )
    return [RecentPost(id=post_id, title=name, url=f"{path}/{slug}", image_url=image,
                       published_at=published, excerpt=excerpt or "")
            for post_id, name, slug, image, published, excerpt in rows if slug]


async def list_public_child_spaces(db, space_id, *, mentioned_in: str = "", active_id: uuid.UUID | None = None, search="", starts_after=None, starts_before=None, limit=10, config, space_type: SpaceType | None = None, offset=0, undated_offset=0, timeframe: EventTimeframe = "all", window: EventWindow | None = None, sort_by="created_desc", time_zone: str = "UTC"):
    """Public direct-child listings only; child sources and private fields stay scoped."""
    from datetime import datetime, timezone, timedelta
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    from app.models.yullo_config import YulloConfig
    from app.yullo.services.entities.service import public_entity_predicates
    from app.yullo.services.entities.presentation import public_booking_links
    from app.models.yullo_space_entity import YulloSpaceEntity
    from app.yullo.services.entities.payloads import project_public_entity_payload

    if timeframe not in ("all", "upcoming", "past") or sort_by not in ("date_asc", "date_desc", "created_desc", "name_asc") or window not in (None, "today", "24_hours", "week", "month", "year"):
        raise HTTPException(422, "Invalid event listing filters")
    if not 1 <= limit <= 20 or offset < 0 or undated_offset < 0:
        raise HTTPException(422, "Invalid listing page")
    if window and ((timeframe == "past" and window != "today") or starts_after or starts_before):
        raise HTTPException(422, "Choose a relative window or explicit date bounds")
    try:
        zone = ZoneInfo(time_zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Choose a valid IANA timezone") from None
    now = datetime.now(timezone.utc)
    if window == "today":
        midnight = now.astimezone(zone).replace(hour=0, minute=0, second=0, microsecond=0)
        starts_after, starts_before = midnight.astimezone(timezone.utc), (midnight + timedelta(days=1)).astimezone(timezone.utc)
    elif window:
        starts_after = now
        starts_before = _event_window_end(now if window == "24_hours" else now.astimezone(zone), window).astimezone(timezone.utc)
    if timeframe == "past" and window != "today":
        starts_before = min(starts_before, now) if starts_before else now
    if starts_after and starts_before and starts_after > starts_before:
        raise HTTPException(422, "Date range is reversed")

    parent = (await db.execute(select(Space, YulloSpace).join(
        YulloSpace, YulloSpace.space_id == Space.id,
    ).where(Space.id == space_id, Space.product == "yullo", Space.active.is_(True),
            Space.status == "live", YulloSpace.lifecycle_status == "live"))).first()
    if not parent:
        return {"status": "unavailable", "subspaces": []}
    parent_path = await live_branch_path(db, parent[0], parent[1])
    if not parent_path:
        return {"status": "unavailable", "subspaces": []}
    statement = select(Space, YulloConfig, YulloSpace).join(YulloSpace, YulloSpace.space_id == Space.id).outerjoin(
        YulloConfig, YulloConfig.space_id == Space.id,
    ).where(_live_child_of(parent[0]))
    if space_type is not None:
        statement = statement.where(YulloSpace.space_type == space_type)
    if mentioned_in:
        statement = statement.where(or_(
            Space.id == active_id,
            func.strpos(mentioned_in, func.lower(Space.display_name)) > 0,
            func.strpos(mentioned_in, "/" + Space.slug) > 0,
        ))
    if search:
        statement = statement.where(Space.display_name.icontains(search, autoescape=True))
    if sort_by == "created_desc":
        statement = statement.order_by(Space.created_at.desc(), Space.display_name, Space.id)
    elif sort_by == "name_asc":
        statement = statement.order_by(func.lower(Space.display_name), Space.id)
    else:
        statement = statement.order_by(Space.id)
    database_paged = not mentioned_in and sort_by in ("created_desc", "name_asc") and timeframe == "all" and not (window or starts_after or starts_before)
    total_matches = None
    if mentioned_in:
        statement = statement.limit(limit + 1)
    elif database_paged:
        total_matches = await db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
        statement = statement.offset(offset).limit(limit)
    rows = (await db.execute(statement)).all()
    if mentioned_in and len(rows) > limit:
        return {"status": "ambiguous", "subspaces": [], "has_more": True}
    # max_candidates controls query batch size, never a truncation before date filtering.
    records_by_space = {}
    for index in range(0, len(rows), config.max_candidates):
        batch = rows[index:index + config.max_candidates]
        records = (await db.execute(select(YulloSpaceEntity).where(
            or_(*(and_(*public_entity_predicates(child.id)) for child, _, _ in batch)),
            YulloSpaceEntity.entity_type.in_(("event", "location", "action")),
        ).order_by(YulloSpaceEntity.sort_order, YulloSpaceEntity.id))).scalars().all()
        for record in records:
            if record.disclosure_mode in (None, "direct"):
                records_by_space.setdefault(record.space_id, []).append(record)
    events, undated = [], []
    created = {}
    for child, child_config, extension in rows:
        records = records_by_space.get(child.id, [])
        # Match this event's title; unrelated extracted events cannot supply its dates.
        payloads = [(record, project_public_entity_payload(record, direct_only=True)) for record in records if record.entity_type == "event"]
        canonical = next((payload for record, payload in payloads if record.identity_key == "space-event"), None)
        matching = [payload for _, payload in payloads if str(payload.get("title", "")).strip().casefold() == child.display_name.strip().casefold()]
        event = (canonical if canonical is not None else matching[0] if len(matching) == 1 else {}) if extension.space_type == "event" else {}
        start = _event_timestamp(event.get("starts_at"))
        end = _event_timestamp(event.get("ends_at"))
        if end and start and end < start:
            end = None
        status = "schedule_unavailable" if start is None else "ended" if end and end <= now else "upcoming" if start > now else "ongoing" if end else "started_end_unknown"
        location = next((project_public_entity_payload(record, direct_only=True) for record in records
                         if record.entity_type == "location" and str(record.id) == event.get("location_entity_id")), {})
        if not event and not location and extension.space_type == "event":
            location = next((project_public_entity_payload(record, direct_only=True) for record in records
                             if record.entity_type == "location" and record.identity_key == "event-venue"), {})
        settings = child_config.settings if child_config and isinstance(child_config.settings, dict) else {}
        identity = settings.get("identity") or {}
        if not isinstance(identity, dict):
            identity = {}
        booking_links = public_booking_links(records, include_other=True)
        item = {"id": str(child.id), "space_type": extension.space_type,
                       "type_label": saved_type_label(extension.space_type, settings), "title": child.display_name, "url": f"{parent_path}/{child.slug}", "cover_url": child.logo_url,
                       "description": identity.get("description") or "",
                       "starts_at": start.isoformat() if start else None,
                       "ends_at": end.isoformat() if end else None, "event_status": status, "is_remote": event.get("is_remote"),
                       "location": {key: location[key] for key in ("name", "address", "map_url") if location.get(key)} or None,
                       "registration_url": event.get("registration_url"), "booking_links": booking_links}
        if (starts_after or starts_before or timeframe != "all") and start is None:
            undated.append(item)
            continue
        if window == "today" and start:
            # Whole-day activity includes a known multi-day event overlapping today.
            if start >= starts_before or (end <= starts_after if end else start < starts_after):
                continue
        elif start and ((starts_after and start < starts_after) or (starts_before and start > starts_before)):
            continue
        if timeframe == "upcoming" and window != "today" and status == "ended":
            continue
        if timeframe == "past" and window != "today" and start and start >= now:
            continue
        created[item["url"]] = child.created_at.timestamp() if child.created_at else 0
        events.append(item)
    if not database_paged and sort_by == "created_desc":
        events.sort(key=lambda item: (-created[item["url"]], item["title"], item["id"]))
    elif not database_paged and sort_by == "name_asc":
        events.sort(key=lambda item: (item["title"].casefold(), item["id"]))
    elif not database_paged:
        direction = -1 if sort_by == "date_desc" else 1
        events.sort(key=lambda item: (direction * datetime.fromisoformat(item["starts_at"]).timestamp() if item["starts_at"] else float("inf"), item["title"], item["id"]))
    total = total_matches if database_paged else len(events)
    page_start = 0 if database_paged else offset
    result = {"status": "success", "as_of": now.isoformat(),
              "subspaces": events[page_start:page_start + limit], "total": total,
              "has_more": total > offset + limit,
              "next_offset": offset + limit if total > offset + limit else None,
              "undated_subspaces": undated[undated_offset:undated_offset + limit], "undated_total": len(undated),
              "undated_has_more": len(undated) > undated_offset + limit,
              "undated_next_offset": undated_offset + limit if len(undated) > undated_offset + limit else None,
              "sort_by": sort_by, "time_zone": time_zone, "starts_after": starts_after.isoformat() if starts_after else None,
              "starts_before": starts_before.isoformat() if starts_before else None,
              "date_filter_excludes_unknown_dates": bool(starts_after or starts_before or timeframe != "all")}
    logger.info("yullo.subspaces.listed", extra={"space_id": str(space_id), "returned": len(result["subspaces"]), "has_more": result["has_more"]})
    return result


async def list_public_child_events(db, space_id, *, config, scan_all=False, **filters):
    """Keep the event/public-page contract while sharing complete listing reads."""
    result = await list_public_child_spaces(db, space_id, config=config, space_type=SpaceType.event,
                                          **{"sort_by": "date_asc", **filters})
    result["events"] = result.pop("subspaces", [])
    result["undated_events"] = result.pop("undated_subspaces", [])
    return result


async def upcoming_public_child_events(db, space_id, *, parent_slug, is_subspace=False):
    """Share the public listing projection between Studio and the visitor page."""
    from datetime import datetime, timezone
    from app.yullo.config.inference import get_event_listing_config
    from app.yullo.schemas.appearance import UpcomingEvent

    config = get_event_listing_config()
    if is_subspace or not config.enabled:
        return []
    # Scan all direct children so the candidate cap cannot hide an earlier event.
    result = await list_public_child_events(
        db, space_id, starts_after=datetime.now(timezone.utc), limit=3,
        config=config, scan_all=True,
    )
    return [UpcomingEvent(
        title=item["title"], url=item["url"],
        cover_url=item["cover_url"], starts_at=item["starts_at"],
        location=item["location"], is_remote=item["is_remote"],
    ) for item in result["events"]]


def build_event_listing_tools(db, context, *, config):
    """Register compatible event search plus paginated listings for every child type."""
    from agno.tools.function import Function
    from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

    if not config.enabled:
        return []

    class SubspaceFilters(BaseModel):
        model_config = ConfigDict(extra="forbid")
        search: str = Field(default="", max_length=200)
        space_type: SpaceType | None = None
        limit: int = Field(default=10, ge=1, le=20)
        offset: int = Field(default=0, ge=0)
        sort_by: Literal["name_asc", "created_desc"] = "name_asc"

    class EventFilters(BaseModel):
        model_config = ConfigDict(extra="forbid")
        search: str = Field(default="", max_length=200, description="Event title search only. Leave empty for general listings; do not search the parent business name.")
        starts_after: AwareDatetime | None = Field(default=None, description="Timezone-aware ISO timestamp only for an explicitly requested date range; otherwise omit or use null.")
        starts_before: AwareDatetime | None = Field(default=None, description="Timezone-aware ISO timestamp only for an explicitly requested date range; otherwise omit or use null.")
        limit: int = Field(default=10, ge=1, le=20)
        offset: int = Field(default=0, ge=0)
        undated_offset: int = Field(default=0, ge=0)
        timeframe: EventTimeframe = Field(default="all", description="Use all for general event questions. Use upcoming or past only when the visitor requests it.")
        window: EventWindow | None = Field(default=None, description="Use null or omit unless the visitor explicitly requests today, the next 24 hours, week, month or year.")
        sort_by: EventSort = "date_asc"
        time_zone: str = Field(default="UTC", min_length=1, max_length=64)

        @field_validator("starts_after", "starts_before", mode="before")
        @classmethod
        def unset_blank_filter(cls, value):
            # Some model clients serialize unused optional strings as empty text.
            return None if isinstance(value, str) and not value.strip() else value

        @model_validator(mode="after")
        def ordered(self):
            if self.window and ((self.timeframe == "past" and self.window != "today") or self.starts_after or self.starts_before):
                raise ValueError("Choose a relative window or explicit date bounds")
            if self.starts_after and self.starts_before and self.starts_after > self.starts_before:
                raise ValueError("Date range is reversed")
            return self

    async def lookup(filters, *, events_only):
        try:
            # Independent read-only session also survives failed retrieval transactions.
            bind = db.bind.engine if isinstance(db.bind, AsyncConnection) else db.bind
            if bind is None:
                raise RuntimeError("Listing database is not configured")
            async with AsyncSession(bind=bind, expire_on_commit=False, autoflush=False) as listing_db:
                await listing_db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
                values = filters.model_dump()
                values["limit"] = min(filters.limit, config.max_results)
                reader = list_public_child_events if events_only else list_public_child_spaces
                return await reader(listing_db, context.space_id, config=config, **values)
        except Exception as error:
            if isinstance(error, HTTPException) and error.status_code == 422:
                return {"status": "invalid_filters", "message": "Choose valid listing filters."}
            logger.warning("yullo.subspaces.list_failed space_id=%s error_type=%s", context.space_id, type(error).__name__,
                           extra={"space_id": str(context.space_id), "error_type": type(error).__name__})
            return {"status": "unavailable", "message": "Space listings are temporarily unavailable."}

    async def list_events(search: str = "", starts_after: str | None = None, starts_before: str | None = None, limit: int = 10, timeframe: EventTimeframe = "all", window: EventWindow | None = None, sort_by: EventSort = "date_asc", time_zone: str = "UTC", offset: int = 0, undated_offset: int = 0) -> dict:
        """List published direct-child events. General questions use all; upcoming/past use timeframe. Relative windows: today/24_hours/week/month/year in time_zone. ISO bounds must include timezone. Continue with next_offset; undated events have independent undated_next_offset. No private child knowledge is read."""
        try:
            filters = EventFilters(search=search, starts_after=starts_after, starts_before=starts_before, limit=limit, timeframe=timeframe, window=window, sort_by=sort_by, time_zone=time_zone, offset=offset, undated_offset=undated_offset)
        except ValidationError as error:
            logger.warning("yullo.events.invalid_filters", extra={
                "space_id": str(context.space_id),
                "fields": [".".join(map(str, item["loc"])) or "filters" for item in error.errors(include_input=False)],
            })
            return {"status": "invalid_filters", "message": "Correct the filters and retry. General event questions use timeframe=all with window, starts_after and starts_before omitted or null. Explicit dates require a timezone; limit is 1 to 20 and offsets are nonnegative."}
        return await lookup(filters, events_only=True)

    async def list_subspaces(search: str = "", space_type: SpaceType | None = None, limit: int = 10, offset: int = 0, sort_by: Literal["name_asc", "created_desc"] = "name_asc") -> dict:
        """List this Space's published direct children of every type: events, posts, services, projects, locations, communities, jobs, other and generic spaces. Omit space_type to include all. Returns public identity, verified page URLs and public action links. Continue with next_offset while has_more; total counts matching children. Use list_events for date filters. Never searches child sources or grandchildren."""
        try:
            filters = SubspaceFilters(search=search, space_type=space_type, limit=limit, offset=offset, sort_by=sort_by)
        except ValidationError:
            return {"status": "invalid_filters", "message": "Choose a supported Space type, nonnegative offset and a limit from 1 to 20."}
        return await lookup(filters, events_only=False)

    event_tool = Function.from_callable(list_events)
    subspace_tool = Function.from_callable(list_subspaces)
    # Agno's callable inference drops null from optional unions. Publish the same
    # Pydantic contract used for validation so models can actually leave dates unset.
    event_tool.parameters = EventFilters.model_json_schema()
    return [event_tool, subspace_tool]


async def live_branch_path(db, space, extension, *, ancestor_cache=None):
    """Every ancestor must be live, same-owner and Yullo; cycles fail closed."""
    parts, seen = [], set()
    cache = ancestor_cache if ancestor_cache is not None else {}
    owner_id = space.owner_user_id
    while True:
        if (space.id in seen or len(seen) >= MAX_BRANCH_DEPTH or space.owner_user_id != owner_id
                or space.product != "yullo" or not space.active or space.status != "live"
                or extension.lifecycle_status != "live"):
            return None
        seen.add(space.id)
        parts.append(space.slug)
        if extension.parent_space_id is None:
            return "/" + "/".join(reversed(parts))
        parent_id = extension.parent_space_id
        key = (owner_id, parent_id)
        if key not in cache:
            cache[key] = (await db.execute(select(Space, YulloSpace).join(
                YulloSpace, YulloSpace.space_id == Space.id,
            ).where(Space.id == parent_id, Space.owner_user_id == owner_id, Space.product == "yullo"))).first()
        row = cache[key]
        if not row:
            return None
        space, extension = row


async def require_live_branch(db: AsyncSession, space_id: uuid.UUID, *, owner_id: uuid.UUID | None = None) -> str:
    """Use the same disclosure rule for deep links, assets, chat and owner sharing."""
    statement = select(Space, YulloSpace).join(YulloSpace, YulloSpace.space_id == Space.id).where(
        Space.id == space_id, Space.product == "yullo", Space.active.is_(True),
        Space.status == "live", YulloSpace.lifecycle_status == "live",
    )
    if owner_id is not None:
        statement = statement.where(Space.owner_user_id == owner_id)
    row = (await db.execute(statement)).first()
    path = await live_branch_path(db, *row) if row else None
    if not path:
        raise HTTPException(404, "Space not found")
    return path
