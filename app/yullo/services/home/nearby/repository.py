"""Read canonical Yullo entities; discovery never reads knowledge or conversations."""
from collections.abc import AsyncIterator
from math import cos, radians
from datetime import datetime, timezone
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Float, String, and_, case, cast, false, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.space import Space
from app.models.yullo_space import YulloSpace
from app.models.yullo_space_entity import YulloSpaceEntity
from app.yullo.schemas.nearby import NearbyArea, NearbyOrigin, NearbyRequest
from app.yullo.services.entities.payloads import project_public_entity_payload
from app.yullo.services.entities.service import PUBLIC_REVIEW_STATUSES, public_entity_predicates
from app.yullo.services.home.nearby.ranking import NearbyCandidate


def _area(payload: dict) -> NearbyArea:
    return NearbyArea(**{key: payload.get(key) for key in NearbyArea.model_fields})


async def load_origins(db: AsyncSession, user_id: UUID) -> list[NearbyOrigin]:
    rows = await db.execute(
        select(YulloSpaceEntity, Space.display_name)
        .join(Space, Space.id == YulloSpaceEntity.space_id)
        .join(YulloSpace, YulloSpace.space_id == Space.id)
        .where(
            Space.owner_user_id == user_id, Space.product == "yullo", Space.active.is_(True),
            YulloSpaceEntity.entity_type == "location", YulloSpaceEntity.is_active.is_(True),
            YulloSpaceEntity.review_status.in_(PUBLIC_REVIEW_STATUSES),
        ).order_by(Space.id, YulloSpaceEntity.sort_order, YulloSpaceEntity.id)
    )
    origins = []
    for entity, space_name in rows:
        payload = entity.payload_json or {}
        if payload.get("is_remote") is True:
            continue
        try:
            area = _area(payload)
        except ValidationError:
            continue
        if area.latitude is None and area.country_code is None:
            continue
        origins.append(NearbyOrigin(
            **area.model_dump(), id=entity.id, name=payload.get("name") or "Location",
            space_id=entity.space_id, space_name=space_name,
        ))
    return origins


def _discovery_payload(entity: YulloSpaceEntity) -> dict:
    payload = project_public_entity_payload(entity)
    raw = entity.field_policies or {}
    fields = raw.get("fields", raw) if isinstance(raw, dict) else {}
    if not isinstance(fields, dict):
        return {}
    # Discovery is direct disclosure. Aura-only/on-request fields cannot rank or display.
    for key, policy in fields.items():
        visibility = policy.get("visibility") if isinstance(policy, dict) else policy
        disclosure = policy.get("disclosureMode", policy.get("disclosure_mode")) if isinstance(policy, dict) else None
        if visibility not in (None, "public") or disclosure not in (None, "direct"):
            if isinstance(key, str):
                payload.pop(key.split(".")[0], None)
    return payload


def _event_time(value: str | None) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except ValueError:
        return None


def _location_filter(area: NearbyArea, request: NearbyRequest, radius_km: float):
    """Conservative SQL shortlist. Final distance and field permissions are checked in Python."""
    data = YulloSpaceEntity.payload_json
    matches = []
    if request.scope in ("all", "remote"):
        matches.append(data["is_remote"].astext == "true")
    if area.country_code and request.scope in ("all", "city"):
        country = func.btrim(data["country_code"].astext) == area.country_code
        if area.city and area.city.isascii():
            city = data["city"].astext
            # Keep non-ASCII names for the Unicode casefold comparison in ranking.
            country = and_(country, or_(func.lower(func.btrim(city)) == area.city.lower(),
                                        func.octet_length(city) != func.length(city)))
        matches.append(country)
    if area.latitude is not None and request.scope in ("all", "nearby"):
        delta = radius_km / 110.0
        # Only cast ordinary decimals. Legacy formats go through validated parsing.
        def coordinate(key):
            text = data[key].astext
            return case((text.op("~")(r"^-?[0-9]{1,3}([.][0-9]{1,20})?$"), cast(text, Float)))

        lat = coordinate("latitude")
        bounds = [data["latitude"].astext.is_not(None),
                  or_(lat.is_(None), lat.between(area.latitude - delta, area.latitude + delta))]
        edge = abs(area.latitude) + delta
        if edge < 90:
            lon = coordinate("longitude")
            gap = func.abs(lon - area.longitude)
            span = delta / cos(radians(edge))
            bounds.append(or_(lon.is_(None), gap <= span, gap >= 360 - span))
        matches.append(and_(*bounds))
    return or_(false(), *matches)


async def load_candidates(db: AsyncSession, now: datetime, area: NearbyArea, request: NearbyRequest,
                          radius_km: float) -> AsyncIterator[NearbyCandidate]:
    entity = YulloSpaceEntity
    eligible = (
        Space.product == "yullo", Space.active.is_(True), Space.status == "live",
        YulloSpace.lifecycle_status == "live", *public_entity_predicates(Space.id),
        or_(entity.visibility.is_(None), entity.visibility == "public"),
        or_(entity.disclosure_mode.is_(None), entity.disclosure_mode == "direct"),
    )
    base = (select(entity, Space.display_name, Space.slug, Space.logo_url)
            .join(Space, Space.id == entity.space_id)
            .join(YulloSpace, YulloSpace.space_id == Space.id).where(*eligible))
    locations = (base.with_only_columns(entity.space_id, entity.id)
                 .where(entity.entity_type == "location", _location_filter(area, request, radius_km))
                 .cte("matched_locations"))
    linked = tuple_(entity.space_id, entity.payload_json["location_entity_id"].astext).in_(
        select(locations.c.space_id, cast(locations.c.id, String)))
    remote_event = entity.payload_json["is_remote"].astext == "true"
    statement = base.where(or_(
        and_(entity.entity_type == "location", entity.id.in_(select(locations.c.id))),
        and_(entity.entity_type == "event", or_(remote_event, linked)),
    )).order_by(entity.space_id, entity.entity_type.desc()).execution_options(yield_per=256)

    # Read locations before events within each Space. Never retain unrelated Spaces' rows.
    rows = await db.stream(statement)
    current_space = None
    locations_by_id = {}
    async for entity, name, slug, logo in rows:
        if entity.space_id != current_space:
            current_space = entity.space_id
            locations_by_id.clear()
        payload = _discovery_payload(entity)
        if entity.entity_type == "location":
            try:
                location_area = _area(payload)
            except ValidationError:
                continue
            remote = payload.get("is_remote") is True
            locations_by_id[str(entity.id)] = location_area, remote
            yield NearbyCandidate(
                id=f"space:{entity.space_id}", kind="space", space_id=entity.space_id,
                space_name=name, slug=slug, title=name, area=location_area, is_remote=remote, logo_url=logo,
            )
            continue
        if entity.entity_type != "event" or not payload.get("title"):
            continue
        starts = _event_time(payload.get("starts_at"))
        ends = _event_time(payload.get("ends_at"))
        if starts is None or (payload.get("ends_at") and ends is None):
            continue
        if (ends or starts) < now or (ends and ends < starts):
            continue
        remote = payload.get("is_remote") is True
        location = locations_by_id.get(payload.get("location_entity_id"))
        if remote:
            event_area = NearbyArea()
        elif location:
            event_area, remote = location
        else:
            continue
        yield NearbyCandidate(
            id=f"event:{entity.id}", kind="event", space_id=entity.space_id,
            space_name=name, slug=slug, title=payload["title"], area=event_area, logo_url=logo,
            is_remote=remote, starts_at=starts,
        )
