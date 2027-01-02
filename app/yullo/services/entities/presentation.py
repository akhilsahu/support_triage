"""One disclosure-safe static-page projection for Studio and public views."""
from urllib.parse import urlsplit

from app.models.yullo_space_entity import YulloSpaceEntity
from app.yullo.schemas.forms.identity import MAX_SOCIAL_LINKS
from app.yullo.services.entities.payloads import project_public_entity_payload, _remove_payload_path


def _managed_kind(entity):
    if entity.entity_type == 'location':
        return 'location'
    if entity.entity_type == 'action' and (entity.payload_json or {}).get('kind') == 'booking':
        return 'booking'
    return None


async def managed_page_records(db, space_id):
    """Resolve owner precedence before filtering for public visibility."""
    from sqlalchemy import select

    rows = (await db.scalars(select(YulloSpaceEntity).where(
        YulloSpaceEntity.space_id == space_id,
        YulloSpaceEntity.entity_type.in_(('action', 'location')),
        YulloSpaceEntity.review_status.in_(('owner_confirmed', 'source_authoritative')),
    ))).all()
    kinds, owner_kinds = set(), set()
    for row in rows:
        kind = _managed_kind(row)
        if kind and (row.is_active or row.origin_type == 'owner'):
            kinds.add(kind)
            if row.origin_type == 'owner' or row.review_status == 'owner_confirmed':
                owner_kinds.add(kind)
    overridden = {str(row.id) for row in rows if _managed_kind(row) in owner_kinds
                  and row.origin_type != 'owner' and row.review_status != 'owner_confirmed'}
    return kinds, overridden


def filter_extracted_cards(content, kinds, overridden):
    keys = {'dining:address': 'location', 'dining:book': 'booking'}
    sections = []
    for section in content.sections:
        items = [item for item in section.items if keys.get(item.key) not in kinds
                 and item.source_entity_id not in overridden]
        if items or section.gallery_video_ids:
            sections.append(section.model_copy(update={'items': items}))
    return content.model_copy(update={'sections': sections})


def _page_payload(entity):
    if (not entity.is_active or not entity.is_public
            or entity.review_status not in ("owner_confirmed", "source_authoritative")
            or entity.visibility not in (None, "public")
            or entity.disclosure_mode not in (None, "direct")):
        return {}
    payload = project_public_entity_payload(entity, direct_only=True)
    policies = entity.field_policies or {}
    fields = policies.get("fields", policies) if isinstance(policies, dict) else None
    if not isinstance(fields, dict):
        return {}
    for path, policy in fields.items():
        if not isinstance(path, str):
            continue
        visibility = policy.get("visibility") if isinstance(policy, dict) else policy
        if visibility not in (None, "public"):
            _remove_payload_path(payload, path)
    return payload


async def public_profile_links(db, space_id, identity):
    """Only explicit profile links and the owner’s directly visible website."""
    from sqlalchemy import select
    from app.yullo.services.entities.service import public_entity_predicates

    website = await db.scalar(select(YulloSpaceEntity).where(
        *public_entity_predicates(space_id), YulloSpaceEntity.identity_key == "space-website",
        YulloSpaceEntity.entity_type == "contact_channel", YulloSpaceEntity.origin_type == "owner",
    ))
    payload = _page_payload(website) if website else {}
    links = identity.get("social_links")
    candidates = list(links[:MAX_SOCIAL_LINKS]) if isinstance(links, list) else []
    if payload.get("channel") == "website":
        candidates.append(payload.get("value"))
    result = {}
    for value in candidates:
        if not isinstance(value, str) or len(value) > 500 or "\\" in value:
            continue
        try:
            url = urlsplit(value)
            if url.scheme in ("http", "https") and url.hostname and url.username is None and url.password is None:
                result.setdefault((url.scheme, url.hostname, url.port, url.path.rstrip("/"), url.query, url.fragment), value)
        except ValueError:
            continue
    return list(result.values())


def public_link_labels(identity, links):
    # A removed or private destination must not leak via its old label.
    labels = identity.get("profile_link_labels") or {}
    return {url: labels[url] for url in links if url in labels}


def _action_link(entity, payload):
    label, url = payload.get("label"), payload.get("destination_url")
    if not isinstance(label, str) or not label.strip() or not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
    except ValueError:
        return None
    return {"id": str(entity.id), "label": label.strip(), "url": url}


def public_booking_links(entities: list[YulloSpaceEntity], *, include_other: bool = False) -> list[dict[str, str]]:
    """Project static-page links; public-Aura permission alone is insufficient."""
    links = []
    if include_other:
        entities = sorted(entities, key=lambda entity: (entity.payload_json or {}).get("kind") != "booking")
    for entity in entities:
        if entity.entity_type != "action":
            continue
        payload = _page_payload(entity)
        if payload.get("kind") not in (("booking", "enquiry", "external_link") if include_other else ("booking",)):
            continue
        link = _action_link(entity, payload)
        if link:
            links.append(link)
    return links


def _page_details(eligible, *, space_type, space_name):
    event = next((payload for entity, payload in eligible
                  if entity.entity_type == "event" and payload and
                  (entity.identity_key == "space-event" or payload.get("title") == space_name)), {}) if space_type == "event" else {}
    venue = next((payload for entity, payload in eligible if entity.entity_type == "location"
                  and payload and str(entity.id) == event.get("location_entity_id")), {})
    if space_type == "event" and not event and not venue:
        # Canonical venue visibility is independent of a private event schedule.
        venue = next((payload for entity, payload in eligible if entity.entity_type == "location"
                      and entity.identity_key == "event-venue" and payload), {})
    if space_type != "event":
        venue = next((payload for entity, payload in eligible if entity.entity_type == "location" and payload), {})
    location = "Online" if venue.get("is_remote") or event.get("is_remote") else venue.get("address")
    return {
        "spaceType": space_type,
        "startsAt": event.get("starts_at"),
        "endsAt": event.get("ends_at"),
        "locationLabel": location,
        "locationUrl": venue.get("map_url"),
        "latitude": venue.get("latitude") if location and not venue.get("is_remote") else None,
        "longitude": venue.get("longitude") if location and not venue.get("is_remote") else None,
        "isRemote": bool(venue.get("is_remote") or event.get("is_remote")),
    }


def public_page_details(entities, *, space_type, space_name, is_subspace):
    return {
        "bookingLinks": public_booking_links(entities, include_other=is_subspace),
        "pageDetails": _page_details([(entity, _page_payload(entity)) for entity in entities],
                                     space_type=space_type, space_name=space_name),
    }


def owner_preview_page_details(entities, *, space_type, space_name):
    """Owner-authorized Studio data only; never merge this into a public projection."""
    eligible = [(entity, entity.payload_json or {}) for entity in entities
                if entity.is_active and entity.review_status in ("owner_confirmed", "source_authoritative")]
    return _page_details(eligible, space_type=space_type, space_name=space_name)



def owner_preview_booking_links(entities):
    """Owner-authorized authoring data only; never use in public responses/model context."""
    public_ids = {link["id"] for link in public_booking_links(entities)}
    links = []
    for entity in entities:
        if (entity.entity_type != "action" or not entity.is_active
                or entity.review_status not in ("owner_confirmed", "source_authoritative")
                or (entity.payload_json or {}).get("kind") != "booking"):
            continue
        link = _action_link(entity, entity.payload_json)
        if link:
            links.append({**link, "visibleOnPage": link["id"] in public_ids})
    return links


def has_storefront(config):
    return config.chat_style == "products" and any(
        row.type == "products" and row.visible for row in config.sections
    )


async def product_catalog(db, space_id, entities, *, preview=False):
    """Project the complete approved catalog independently of the four highlight slots."""
    from uuid import UUID

    from sqlalchemy import select

    from app.yullo.models.appearance_asset import YulloAppearanceAsset
    from app.yullo.schemas.appearance import CatalogProduct

    rows = []
    ids = set()
    for entity in entities:
        if entity.space_id != space_id or entity.entity_type != "offering" or entity.schema_version != 3:
            continue
        payload = _page_payload(entity)
        if not (payload.get("kind") == "product" and payload.get("photos")
                and payload.get("buy_url") and payload.get("name")):
            continue
        # A restricted alternative must never be presented as an exact match.
        if "link_kind" not in payload:
            continue
        rows.append((entity, payload))
        ids.update(UUID(value) for value in payload["photos"] if not value.startswith("https://"))
    active = set()
    if ids:
        active = {str(value) for value in await db.scalars(select(YulloAppearanceAsset.id).where(
            YulloAppearanceAsset.space_id == space_id, YulloAppearanceAsset.status == "active",
            YulloAppearanceAsset.id.in_(ids),
        ))}
    result = []
    for entity, payload in sorted(rows, key=lambda pair: (pair[0].sort_order, pair[0].created_at, str(pair[0].id))):
        photos = []
        for value in payload["photos"]:
            if value.startswith("https://"):
                photos.append(value)
            elif value in active:
                photos.append(f"/api/v1/yullo/spaces/{space_id}/appearance/assets/{value}/content" if preview
                              else f"/api/v1/yullo/public/assets/{value}")
        if photos:
            result.append(CatalogProduct(
                id=entity.id, name=payload["name"], category=payload.get("category"),
                description=payload.get("description"), price=payload.get("price_amount"),
                currency=payload.get("currency"), photos=photos, buyUrl=payload["buy_url"],
                similar=payload["link_kind"] == "similar",
            ))
    return result
