from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
from collections import Counter
from uuid import UUID

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm_provider import get_async_openai_clients
from app.models.space import Space
from app.models.yullo_config import YulloConfig
from app.models.yullo_space import YulloSpace
from app.models.yullo_space_entity import YulloSpaceEntity
from app.orchestra.ai.appearance_preview.prompts import ASSISTANT_SYSTEM_PROMPT as SYSTEM_PROMPT
from app.orchestra.ai.ingestion.storage import materialize
from app.orchestra.ai.prompts.yullo.industry import with_guidance
from app.yullo.config.appearance import get_appearance_runtime_config
from app.yullo.models.appearance_asset import YulloAppearanceAsset
from app.yullo.schemas.appearance import (
    AppearanceCandidateResponse,
    AppearanceCommandRequest,
    LandingEmphasis,
    PresentationSection,
    PresentationSource,
    SpacePresentationConfig,
)
from app.yullo.schemas.forms.identity import validate_logo_url

from .category import category_brief

logger = logging.getLogger(__name__)


async def _appearance_context(
    db: AsyncSession, *, user_id: UUID, space_id: UUID,
    direct_creator: bool = False, include_image: bool = False, hero_asset_id: UUID | None = None, artwork_source: str = "auto",
) -> dict:
    row = (
        await db.execute(
            select(Space, YulloSpace, YulloConfig)
            .join(YulloSpace, YulloSpace.space_id == Space.id)
            .outerjoin(YulloConfig, YulloConfig.space_id == Space.id)
            .where(
                Space.id == space_id,
                Space.owner_user_id == user_id,
                Space.product == "yullo",
            )
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Yullo Space not found")
    space, yullo_space, yullo_config = row
    identity = ((yullo_config.settings or {}).get("identity") or {}) if yullo_config else {}
    entity_types = (
        await db.scalars(
            select(YulloSpaceEntity.entity_type).where(
                YulloSpaceEntity.space_id == space_id,
                YulloSpaceEntity.is_active.is_(True),
                YulloSpaceEntity.review_status.in_(("owner_confirmed", "source_authoritative")),
            )
        )
    ).all()
    assets = (
        await db.scalars(
            select(YulloAppearanceAsset).where(
                YulloAppearanceAsset.space_id == space_id,
                YulloAppearanceAsset.status == "active",
            )
        )
    ).all()
    reference_image = None
    if include_image and artwork_source == "auto" and get_appearance_runtime_config().assistant_image_enabled:
        selected_asset = next((asset for asset in assets if asset.id == hero_asset_id), None)
        reference_image = await _reference_image(space.logo_url, selected_asset)
    style = None
    creator_evidence = {}
    if include_image and artwork_source != "none" and get_appearance_runtime_config().assistant_image_enabled:
        from app.orchestra.ai.appearance_preview.catalog import visual_works
        from app.orchestra.ai.appearance_preview.visual_style import creator_visual_style
        works = [] if artwork_source == "uploads" else await visual_works(db, space_id)
        if artwork_source in {"instagram", "links"}:
            works = [work for work in works if work["instagram"] == (artwork_source == "instagram")]
        uploads = assets if artwork_source in {"uploads", "auto"} else []
        runtime = get_appearance_runtime_config()
        direct = (direct_creator and runtime.design_tools_enabled and not yullo_space.parent_space_id
                  and (yullo_space.purpose or space.purpose) == "creator")
        style = await creator_visual_style(works, uploads, runtime, contact_sheet=direct)
        if direct:
            creator_evidence["workTitles"] = [w["title"] for w in works[:8]]
            if style and (sheet := style.pop("contactSheet", None)):
                creator_evidence["contactSheet"] = sheet
    return {
        **creator_evidence,
        "artworkVisualStyle": style,
        "referenceImage": reference_image,
        "space": {
            "name": space.display_name,
            "purpose": yullo_space.purpose or space.purpose or "business",
            "category": identity.get("category") or identity.get("subtype"),
            "description": identity.get("description"),
            "hasLogo": bool(space.logo_url),
            "type": yullo_space.space_type,
            "isSubspace": yullo_space.parent_space_id is not None,
            "hasReferenceImage": bool(reference_image),
        },
        "reviewedEntityCounts": dict(Counter(entity_types)),
        "eligibleAssets": [
            {
                "id": str(asset.id),
                "width": asset.width,
                "height": asset.height,
                "hasAltText": bool(asset.alt_text),
                "title": (asset.alt_text or asset.filename or "")[:160],
            }
            for asset in assets
        ],
    }


async def _reference_image(cover: str | None, asset: YulloAppearanceAsset | None) -> str | None:
    """Bounded thumbnail of the authorized cover/asset; never fetch arbitrary URLs."""
    runtime = get_appearance_runtime_config()

    def thumbnail(body: bytes) -> str:
        if len(body) > runtime.max_asset_bytes:
            raise ValueError("Image exceeds appearance limit")
        with Image.open(io.BytesIO(body)) as image:
            if image.width * image.height > runtime.max_asset_pixels:
                raise ValueError("Image exceeds pixel limit")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((768, 768))
            rgba = image.convert("RGBA")
            flattened = Image.new("RGB", rgba.size, "white")
            flattened.paste(rgba, mask=rgba.getchannel("A"))
            output = io.BytesIO()
            flattened.save(output, "JPEG", quality=80)
        return "data:image/jpeg;base64," + base64.b64encode(output.getvalue()).decode("ascii")

    try:
        if asset:
            async with materialize(asset.storage_key) as path:
                if path.stat().st_size > runtime.max_asset_bytes:
                    raise ValueError("Image exceeds appearance limit")
                return await asyncio.to_thread(lambda: thumbnail(path.read_bytes()))
        if cover and cover.startswith("data:"):
            validate_logo_url(cover)
            return await asyncio.to_thread(thumbnail, base64.b64decode(cover.partition(",")[2], validate=True))
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.info("yullo.appearance.reference_image_unavailable", extra={"error_type": type(exc).__name__})
    return None


def _allowed_values() -> dict:
    return {
        "themePreset": ["clean", "professional", "technical", "warm", "editorial", "visual", "bold", "minimal", "personal", "community", "trustworthy"],
        "landingEmphasis": ["balanced", "visual", "services", "local", "minimal"],
        "accent": ["yullo", "blue", "cyan", "violet", "coral", "forest", "neutral"],
        "accentColor": "Optional #RRGGBB from reference artwork; null uses the named accent",
        "backgroundColor": "Optional #RRGGBB canvas",
        "haloColor": "Optional #RRGGBB ambient glow",
        "backgroundTreatment": ["soft", "light", "dark", "image"],
        "heroLayout": ["centered", "image_left", "image_right", "image_background"],
        "heroVisible": [True, False],
        "visualDensity": ["minimal", "balanced", "expressive"],
        "networkIntensity": ["none", "very_low", "low"],
        "contentLayout": ["left", "center", "right", "stretch"],
        "headingFont": ["theme", "sans", "serif", "mono"],
        "cardCorners": ["theme", "square", "soft", "round"],
        "reader": "Optional object with label (1–80 characters) and ordered ids (0–64 exact UUIDs from readerFiles), optional featured boolean and openingPage number",
        "galleryLayout": ["collage", "pairs", "stack"],
        "sectionTypes": ["identity", "services", "portfolio", "products", "location", "featured", "upcoming_events", "prompt_starters"],
        "sectionVariants": ["grid_2col", "grid_3col", "list"],
    }



async def _complete(payload: dict) -> AppearanceCandidateResponse:
    runtime = get_appearance_runtime_config()
    if not runtime.assistant_enabled:
        raise HTTPException(status_code=503, detail="Appearance assistant is unavailable")
    clients = get_async_openai_clients(
        override_model=runtime.model,
        timeout=runtime.timeout_seconds,
        max_retries=0,
    )
    if not clients:
        raise HTTPException(status_code=503, detail="Appearance assistant is unavailable")

    last_error: Exception | None = None
    context = dict(payload.get("context", {}))
    space = context.get("space", {})
    system = with_guidance(SYSTEM_PROMPT, "appearance", category=space.get("category"),
                           description=space.get("description"), name=space.get("name"))
    reference_image = context.pop("referenceImage", None)
    sheet = context.pop("contactSheet", None)
    if "workTitles" in context:
        from .layouts.creator import DIRECTION_PROMPT
        system += "\n" + DIRECTION_PROMPT
    payload = {**payload, "context": context}
    # Hand-authored sections, including hidden text, are outside the model's remit.
    model_config = dict(payload["currentConfig"])
    model_config.pop("customSections", None)
    message = json.dumps({**payload, "currentConfig": model_config}, separators=(",", ":"))
    pictures = [pic for pic in (reference_image, sheet) if pic]
    user_content = [{"type": "text", "text": message}] + [
        {"type": "image_url", "image_url": {"url": pic, "detail": "low"}} for pic in pictures
    ] if pictures else message
    for provider_name, client, model in clients:
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=1400,
            )
            content = response.choices[0].message.content or "{}"
            raw = json.loads(content)
            if isinstance(raw, dict) and isinstance(raw.get("config"), dict):
                # The service owns provenance; a provider may omit this bookkeeping field.
                if "presentation_source" not in raw["config"]:
                    raw["config"]["presentationSource"] = PresentationSource.aura.value
            selected = raw.pop("plotFactIds", []) if isinstance(raw, dict) else []
            candidate = AppearanceCandidateResponse.model_validate(raw)
            if isinstance(selected, list):
                allowed = {row["id"] for row in context.get("plotAreas", [])}
                candidate.plot_fact_ids = list(dict.fromkeys(
                    key for key in selected if isinstance(key, str) and key in allowed
                ))[:4]
            # Generation cannot change the owner's rebuild preferences. Older providers
            # can omit newer display controls, so retain their current values too.
            current = SpacePresentationConfig.model_validate(payload["currentConfig"])
            retained = {name: getattr(current, name) for name in (
                "custom_sections", "reply_style", "chat_style", "profile_cover_mode", "profile_action", "profile_reel",
                "profile_image_position", "reviews_enabled", "dynamic_posts", "show_subspaces",
                "canvas_pattern", "keep_design", "keep_sections", "artwork_source", "manual_section_order",
            )}
            if payload.get("mode") == "command":
                roots = {
                    re.split(r"[./\[]", path.strip().lstrip("/").removeprefix("config/").removeprefix("config."), maxsplit=1)[0]
                    for path in candidate.changed_paths
                }
                retained.update({name: getattr(current, name)
                                 for name, field in SpacePresentationConfig.model_fields.items()
                                 if name not in roots and field.alias not in roots})
                if "sections" in roots:
                    retained["manual_section_order"] = True
            if current.hero.asset_id and payload.get("mode") in {"initial", "rebuild"}:
                retained["hero"] = current.hero
            retained["reader"] = current.reader
            if current.reader is None and context.get("readerFiles") and payload.get("mode") in {"initial", "rebuild"}:
                reader = candidate.config.reader
                if reader is not None:
                    kinds = {file["id"]: file["kind"] for file in context["readerFiles"]}
                    ids = [str(file_id) for file_id in reader.ids]
                    if (len(ids) == len(set(ids)) and all(key in kinds for key in ids)
                            and (len(ids) <= 1 or all(kinds[key] == "image" for key in ids))):
                        if reader.opening_page != 1:
                            reader = reader.model_copy(update={"opening_page": 1})
                        retained["reader"] = reader
                        # Explicit sheet/series numbers take precedence over model ordering.
                        titles = {file["id"]: file["title"] for file in context["readerFiles"]}
                        numbered = [re.match(r"^(.*?)[ _.-]+(\d+)(?:\b|_)", titles[key].casefold()) for key in ids]
                        if (len(ids) > 1 and all(numbered)
                                and len({m[1] for m in numbered}) == 1
                                and len({int(m[2]) for m in numbered}) == len(ids)):
                            ordered = sorted(zip(numbered, reader.ids), key=lambda pair: int(pair[0][2]))
                            retained["reader"] = reader.model_copy(update={"ids": [key for _, key in ordered]})
            for name in ("heading_font", "card_corners", "gallery_layout"):
                if name not in candidate.config.model_fields_set:
                    retained[name] = getattr(current, name)
            candidate = candidate.model_copy(update={"config": candidate.config.model_copy(update=retained)})
            if payload.get("mode") == "rebuild":
                before = dict(payload["currentConfig"])
                before.pop("presentationSource", None)
                after = candidate.config.model_dump(mode="json", by_alias=True, exclude={"presentation_source"})
                for config in (before, after):
                    if config.get("accentColor"):
                        config["accentColor"] = config["accentColor"].lower()
                if before == after:
                    raise ValueError("Rebuild did not propose an appearance change")
            eligible_ids = {asset["id"] for asset in context.get("eligibleAssets", [])}
            if candidate.config.hero.asset_id and str(candidate.config.hero.asset_id) not in eligible_ids:
                raise ValueError("Suggested hero asset is not eligible for this Space")
            candidate = candidate.model_copy(update={"config": candidate.config.model_copy(
                update={"presentation_source": PresentationSource.aura}
            )})
            return candidate
        except Exception as exc:
            last_error = exc
            logger.warning(
                "yullo.appearance.assistant_provider_failed",
                extra={"provider": provider_name, "error_type": type(exc).__name__},
            )
    raise HTTPException(status_code=503, detail="Appearance assistant could not create a suggestion") from last_error


def plot_areas(facts):
    """Keep an area tied to one numbered parcel. Skip ambiguous or conflicting measurements."""
    areas = {}
    for fact in facts:
        subject = str(fact["subject"]).strip()
        if not re.fullmatch(r"(?:plot|unit|lot|parcel|[a-z]{1,6})[ -]?\d{1,6}[a-z]?", subject, re.I):
            continue
        if not re.fullmatch(r"(?:(?:plot|land|unit|parcel|lot) )?area", str(fact["label"]).strip(), re.I):
            continue
        value = str(fact["value"]).strip()
        if not re.fullmatch(r"\d+(?:[.,]\d+)*(?:\s*(?:sq\.?\s*(?:m|mt|ft|yd)|m²|ft²|acres?))?", value, re.I):
            continue
        key = subject.casefold()
        if key in areas and areas[key] != fact:
            if areas[key] is None or areas[key]["value"] != fact["value"]:
                areas[key] = None
        else:
            areas[key] = fact
    return sorted(({"id": f["id"], "plot": f["subject"], "area": str(f["value"])}
                   for f in areas.values() if f), key=lambda f: int(re.search(r"\d+", f["plot"])[0]))


async def recommend_appearance(
    db: AsyncSession, *, user_id: UUID, space_id: UUID, current: SpacePresentationConfig, mode: str = "recommendation"
) -> AppearanceCandidateResponse:
    runtime = get_appearance_runtime_config()
    shared = []
    chosen = None
    direct_creator = (mode in {"initial", "rebuild"} and not current.keep_design
                      and not current.keep_sections and not current.manual_section_order
                      and current.presentation_source != PresentationSource.owner
                      and not any(getattr(current, k) and getattr(current, k) != current.sampled_colors.get(k)
                                  for k in ("background_color", "accent_color", "halo_color")))
    context = await _appearance_context(db, user_id=user_id, space_id=space_id, include_image=True,
                                        direct_creator=direct_creator, hero_asset_id=current.hero.asset_id,
                                        artwork_source=current.artwork_source)
    # Older drafts stored the selected document before a cover placement existed.
    reader = current.reader
    legacy_reader = bool(reader and len(reader.ids) == 1 and reader.featured is None)
    if mode in {"initial", "rebuild"} and (reader is None or legacy_reader) and not current.keep_design:
        from app.yullo.services.sources.resources import reader_resources
        shared = await reader_resources(db, space_id, owner_preview=True)
        context["readerFiles"] = [
            {"id": row["id"], "kind": row["kind"], "title": row["title"][:160], "pageCount": row.get("pageCount")} for row in shared
        ] + [
            {"id": row["id"], "kind": "image", "title": row["title"]} for row in context["eligibleAssets"]
        ]
    if mode in {"initial", "rebuild"}:
        from .layouts.payment_card import CARD_LAYOUT, GUIDANCE, matches_product
        from .persistence import collect_preview_facts
        facts = await collect_preview_facts(db, space_id)
        context["contentInventory"] = [{"subject": str(f["subject"])[:100], "label": str(f["label"])[:100]}
                                       for f in facts[:48]]
        if matches_product(context["space"]["name"], facts):
            context["firstLayout"] = {"sections": CARD_LAYOUT, "guidance": GUIDANCE}
        if (runtime.assistant_image_enabled and current.artwork_source in {"auto", "uploads"}
                and not current.keep_design and not current.hero.asset_id and (reader is None or legacy_reader)):
            from .visual_candidates import choose_visual, source_candidates
            if legacy_reader:
                shared = [file for file in shared if file["id"] == str(reader.ids[0])]
            visuals = await source_candidates(db, space_id, shared, runtime) if current.artwork_source == "auto" else []
            identity_words = set(re.findall(r"[^\W_]{3,}", context["space"]["name"].casefold()))
            uploads = sorted(context["eligibleAssets"], key=lambda a: (
                -len(identity_words.intersection(re.findall(r"[^\W_]{3,}", a["title"].casefold()))),
                -min(a["height"] or 0, a["width"] or 0), a["id"]))
            for item in ([] if legacy_reader else uploads[:3]):
                asset = await db.get(YulloAppearanceAsset, UUID(item["id"]))
                if asset and asset.space_id == space_id:
                    image = await _reference_image(None, asset)
                    if image:
                        visuals.append({"kind": "upload", "id": item["id"], "image": image})
            chosen = await choose_visual(visuals, context, runtime)
            context["openingArtwork"] = ({k: v for k, v in chosen.items() if k in ("id", "kind", "page")}
                                         if chosen else None)
    payload = {"mode": mode, "context": context, "currentConfig": current.model_dump(mode="json", by_alias=True),
               "allowedValues": _allowed_values()}
    if "workTitles" in context:
        from .layouts.creator import DIRECTIONS
        payload["allowedValues"]["sectionVariants"].extend(DIRECTIONS)
    brief = category_brief(context["space"]["category"], context["space"]["description"], context["space"]["name"])
    if brief and brief.plot_cards and mode in {"initial", "rebuild"}:
        from app.orchestra.ai.appearance_preview.persistence import collect_preview_facts
        context["plotAreas"] = plot_areas(await collect_preview_facts(db, space_id))[:64]
    if brief:
        payload["categoryGuidance"] = brief.composition
    style = context.get('artworkVisualStyle')
    try:
        candidate = await _complete(payload)
    except HTTPException as exc:
        if exc.status_code != 503 or not (style or chosen or "workTitles" in context):
            raise
        candidate = AppearanceCandidateResponse(config=current, explanation='', changedPaths=[])
    if chosen:
        config = candidate.config
        if chosen["kind"] == "upload":
            config = config.model_copy(update={"hero": config.hero.model_copy(update={
                "asset_id": UUID(chosen["id"]), "visible": True})})
        else:
            from app.yullo.schemas.appearance import ReaderSettings
            chosen_id = UUID(chosen["id"])
            reader = config.reader
            label = reader.label if reader and reader.ids == [chosen_id] else (
                "View document" if chosen["kind"] == "pdf" else "View photo")
            config = config.model_copy(update={
                "reader": ReaderSettings(label=label, ids=[chosen_id], featured=True, openingPage=chosen.get("page", 1)),
                "hero": config.hero.model_copy(update={"asset_id": None}),
            })
        candidate = candidate.model_copy(update={"config": config})
    if "workTitles" in context:
        from .layouts.creator import apply_direction, profile_direction
        direction = profile_direction(candidate.config, context["space"])
        if direction:
            design = apply_direction(candidate.config, direction, style)
            paths = {field.alias or name for name, field in SpacePresentationConfig.model_fields.items()
                     if getattr(design, name) != getattr(current, name)}
            return candidate.model_copy(update={
                "config": design, "changed_paths": sorted(paths),
                "explanation": f"Chose a {direction} layout for this profile." +
                               (" Colors come from your artwork." if style else ""),
            })
    if not style:
        return candidate
    # Measured colors also work when the optional style provider is offline.
    # Older saved colors can be owner overrides, so retain them on rebuild.
    sampled = {
        'theme_preset': 'editorial' if style['saturation'] < .24 else 'visual',
        'background_treatment': 'dark' if style['dark'] else 'light',
        'visual_density': 'expressive' if style['contrast'] > 60 else 'balanced',
        'presentation_source': PresentationSource.aura,
    }
    if context["space"]["purpose"] != "creator":
        sampled["theme_preset"] = candidate.config.theme_preset
    palette = {'background_color': style['canvas'], 'halo_color': style['accent'], 'accent_color': style['accent']}
    sampled['sampled_colors'] = {}
    for field, color in palette.items():
        existing = getattr(current, field)
        if not existing or current.sampled_colors.get(field) == existing:
            sampled[field] = color
            sampled['sampled_colors'][field] = color
        else:
            sampled[field] = existing
    config = SpacePresentationConfig.model_validate({**candidate.config.model_dump(), **sampled})
    origin = f" including {style['instagramImages']} from Instagram" if style['instagramImages'] else ''
    return AppearanceCandidateResponse(config=config, plot_fact_ids=candidate.plot_fact_ids, explanation=(
        f"Matched the palette and contrast to {style['sampleCount']} artwork {'image' if style['sampleCount'] == 1 else 'images'}{origin}."
    ), changedPaths=sorted(set(candidate.changed_paths) | {field.alias for name, field in SpacePresentationConfig.model_fields.items()
                        if name in sampled and getattr(config, name) != getattr(current, name) and field.alias}))



async def apply_appearance_command(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    request: AppearanceCommandRequest,
) -> AppearanceCandidateResponse:
    context = await _appearance_context(db, user_id=user_id, space_id=space_id, include_image=True, hero_asset_id=request.current_config.hero.asset_id, artwork_source=request.current_config.artwork_source)
    return await _complete(
        {
            "mode": "command",
            "instruction": request.instruction,
            "editPolicy": "Change only requested settings. List the exact top-level config keys changed in changedPaths. "
                          "For order changes, preserve all existing sections and move only the requested sections.",
            "context": context,
            "currentConfig": request.current_config.model_dump(mode="json", by_alias=True),
            "allowedValues": _allowed_values(),
        }
    )


async def rebuild_space_layout(
    db: AsyncSession,
    *,
    user_id: UUID,
    space_id: UUID,
    force: bool = False,
    current_config: SpacePresentationConfig | None = None,
    initialize: bool = False,
):
    from app.orchestra.ai.appearance_preview.persistence import (
        generate_appearance_preview,
        get_appearance,
        get_live_appearance_preview,
    )
    from app.yullo.schemas.appearance_preview import (
        AppearancePreviewRequest,
        AppearanceRebuildLayoutResponse,
    )

    appearance = await get_appearance(db, user_id=user_id, space_id=space_id)
    current = current_config or appearance.effective_config

    space = appearance.space
    category = (space.category or "").strip()
    brief = category_brief(category, space.description, space.display_name)
    first_layout = not force and current.presentation_source == PresentationSource.default and not current.keep_design
    if ((initialize and first_layout) or (force and not current.keep_design)) and not current.keep_sections and not current.manual_section_order:
        from app.orchestra.ai.appearance_preview.layouts.restaurant import first_restaurant_layout

        async def try_dining(layout_space):
            try:
                return await first_restaurant_layout(db, layout_space, current, listing_only=not initialize)
            except Exception as exc:
                logger.warning("yullo.appearance.dining_defaults_unavailable", extra={"error_type": type(exc).__name__})
                return None

        restaurant = await try_dining(space)
        if initialize and not restaurant and not category and not brief:
            from .category import suggest_layout_category

            # Use the grounded category suggestion only for layout. The owner still
            # controls Identity, and unsupported suggestions keep the generic layout.
            try:
                inferred = await asyncio.wait_for(
                    suggest_layout_category(db, user_id=user_id, space_id=space_id), timeout=15,
                )
            except TimeoutError:
                inferred = None
                logger.info("yullo.appearance.category_suggestion_timed_out", extra={"space_id": str(space_id)})
            if inferred:
                brief = category_brief(inferred, None)
                if brief and brief == category_brief("restaurant", None):
                    restaurant = await try_dining(space.model_copy(update={"category": inferred}))
        if restaurant:
            config, content = restaurant
            return AppearanceRebuildLayoutResponse(
                config=config, previewContent=content, explanation="Built from the restaurant’s indexed dining details.",
            )
    if first_layout and brief:
        sections = list(current.sections)
        if not any(s.type == brief.section for s in sections):
            sections.insert(1, PresentationSection(type=brief.section))
        current = current.model_copy(update={"theme_preset": brief.preset, "sections": sections})

    candidate_config: SpacePresentationConfig
    explanation = ""
    selected_plots = []
    if current.keep_design:
        candidate_config = current.model_copy(deep=True)
        explanation = "Kept your design while refreshing eligible sections."
    else:
        try:
            candidate = await recommend_appearance(
                db, user_id=user_id, space_id=space_id, current=current, mode="initial" if initialize else "rebuild"
            )
            candidate_config = candidate.config
            selected_plots = candidate.plot_fact_ids
            explanation = candidate.explanation
        except HTTPException as exc:
            if exc.status_code != 503:
                raise
            logger.warning(
                "yullo.appearance.rebuild_layout_recommend_fallback",
                extra={"space_id": str(space_id), "error_type": type(exc).__name__},
            )
            explanation = "Kept the current theme and rebuilt the content from Space knowledge."
            candidate_config = current.model_copy()

        if first_layout and brief and not any(s.type == brief.section and s.visible for s in candidate_config.sections):
            sections = [s for s in candidate_config.sections if s.type != brief.section]
            sections.insert(1, PresentationSection(type=brief.section))
            candidate_config = candidate_config.model_copy(update={"sections": sections})

        if first_layout and brief and brief.plot_cards and not any(
                section.type.value == 'featured' and section.visible for section in candidate_config.sections):
            sections = [section for section in candidate_config.sections if section.type.value != 'featured']
            sections.insert(2, PresentationSection(type='featured'))
            candidate_config = candidate_config.model_copy(update={'sections': sections})

        # Intelligently ensure grid box layouts (2x2, 2x3 cards) for services and products
        updated_sections = []
        for s in candidate_config.sections:
            if first_layout and brief and s.type == brief.section:
                s = s.model_copy(update={"variant": brief.variant})
            elif s.type.value in ("services", "products") and not s.variant:
                s = s.model_copy(update={"variant": "grid_2col"})
            elif s.type.value == "portfolio" and not s.variant:
                s = s.model_copy(update={"variant": "grid_3col"})
            updated_sections.append(s)

        # A generated layout also gets a usable palette when the style provider omits colors.
        if candidate_config.background_treatment.value == "dark":
            canvas, halo = "#202137", "#AD9CFF"
        elif candidate_config.theme_preset in {"warm", "personal"}:
            canvas, halo = "#F9EFE7", "#C16C52"
        else:
            canvas, halo = "#E7F4F2", "#418F9B"
        if candidate_config.background_treatment.value == "image":
            canvas = None
        candidate_config = candidate_config.model_copy(update={
            "sections": updated_sections,
            "gallery_video_ids": current.gallery_video_ids,
            "background_color": (candidate_config.background_color if "background_color" in candidate_config.sampled_colors else current.background_color) or candidate_config.background_color or canvas,
            "halo_color": (candidate_config.halo_color if "halo_color" in candidate_config.sampled_colors else current.halo_color) or candidate_config.halo_color or halo,
            "presentation_source": PresentationSource.aura,
        })
        # Only the owner can change rebuild preferences.
        candidate_config = candidate_config.model_copy(update={
            "reviews_enabled": current.reviews_enabled, "dynamic_posts": current.dynamic_posts,
            "custom_sections": current.custom_sections,
            "chat_style": current.chat_style,
            "profile_cover_mode": current.profile_cover_mode,
            "profile_action": current.profile_action,
            "profile_reel": current.profile_reel,
            "profile_image_position": current.profile_image_position,
            "show_subspaces": current.show_subspaces, "canvas_pattern": current.canvas_pattern,
            "keep_design": False, "keep_sections": current.keep_sections, "artwork_source": current.artwork_source,
            "manual_section_order": current.manual_section_order,
        })
        if current.manual_section_order:
            positions = {s.type: i for i, s in enumerate(current.sections)}
            candidate_config.sections.sort(key=lambda s: positions.get(s.type, len(positions)))

    # Generate or extract landing preview content
    preview_resp = None
    supplemental = bool(initialize and space.is_subspace and space.subspace_fields
                        and space.subspace_fields.details and not current.keep_design)
    try:
        preview_resp = await generate_appearance_preview(
            db,
            user_id=user_id,
            space_id=space_id,
            supplemental=supplemental,
            displayed_values=[d.value for d in space.subspace_fields.details] if supplemental else None,
            request=AppearancePreviewRequest(
                current_config=candidate_config,
                force=force,
            ),
        )
    except Exception as exc:
        logger.warning(
            "yullo.appearance.rebuild_layout_preview_failed",
            extra={"space_id": str(space_id), "error": str(exc)},
        )

    if preview_resp and preview_resp.content and preview_resp.content.sections:
        preview_content = preview_resp.content
        grounded_ids = preview_resp.grounded_entity_ids
    else:
        preview_content = await get_live_appearance_preview(db, user_id=user_id, space_id=space_id)
        grounded_ids = [
            item.source_entity_id
            for s in preview_content.sections
            for item in s.items
            if item.source_entity_id
        ]

    from .persistence import collect_preview_facts
    if not brief and not current.keep_sections and not current.keep_design and not current.manual_section_order:
        from .layouts.payment_card import sections_from_facts
        facts = await collect_preview_facts(db, space_id)
        used_types = {section.type for section in preview_content.sections}
        used_ids = {str(ref) for section in preview_content.sections for item in section.items
                    for ref in item.source_fact_ids}
        additions = []
        for section in sections_from_facts(appearance.space.display_name, facts):
            if section.type in used_types:
                continue
            items = [item for item in section.items if all(str(ref) not in used_ids for ref in item.source_fact_ids)]
            if items:
                additions.append(section.model_copy(update={"items": items}))
        if additions:
            preview_content.sections.extend(additions)
            kinds = {section.type.value for section in additions}
            ordered = [PresentationSection(type=section.type.value, variant="list") for section in additions]
            remaining = [s for s in candidate_config.sections if s.type.value not in kinds]
            position = next((i + 1 for i, s in enumerate(remaining) if s.type.value == "identity"), 0)
            candidate_config.sections = remaining[:position] + ordered + remaining[position:]

    if initialize and not current.keep_design and not current.keep_sections and not current.manual_section_order:
        # The existing page may already have booking and venue cards but no distinct highlights.
        from app.yullo.schemas.appearance_preview import AppearancePreviewSection
        existing = {i.title.strip().casefold() for s in preview_content.sections for i in s.items}
        if space.subspace_fields:
            existing.update(d.value.strip().casefold() for d in space.subspace_fields.details)
        highlights = {}
        for fact in await collect_preview_facts(db, space_id):
            value = fact['value'].strip()
            if (fact['subject'].casefold() != space.display_name.casefold()
                    or fact['label'].casefold() not in {'highlights', 'event highlights', 'lineup'}
                    or fact.get('note') or not value or len(value) > 120 or value.casefold() in existing):
                continue
            highlights.setdefault(value.casefold(), dict(key='fact:' + fact['id'], title=value,
                                                        source='grounded', sourceFactIds=[fact['id']]))
        if highlights:
            services = next((s for s in preview_content.sections if s.type.value == 'services'), None)
            items = [highlights[k] for k in sorted(highlights)]
            if services:
                services.items.extend(AppearancePreviewSection.model_validate(dict(
                    type='services', heading='Highlights', items=items[:12 - len(services.items)])).items)
            else:
                preview_content.sections.append(AppearancePreviewSection.model_validate(dict(
                    type='services', heading='Highlights', items=items[:12])))
            candidate_config.sections = [s for s in candidate_config.sections if s.type.value != 'services']
            candidate_config.sections.insert(1, PresentationSection(type='services', variant='list'))

    if not preview_content.sections and not current.keep_sections and not current.keep_design:
        from app.yullo.schemas.appearance_preview import AppearancePreviewSection
        facts = await collect_preview_facts(db, space_id)
        unique = set()
        items = []
        for fact in sorted(facts, key=lambda f: (
                str(f['subject']).casefold() not in ' '.join([appearance.space.display_name,
                    *(doc.title for doc in appearance.space.reader_resources)]).casefold(),
                str(f['subject']), str(f['label']))):
            title = f"{fact['subject']} · {fact['label']}"
            description = ' · '.join(str(value) for value in [fact['value'], fact.get('note')] if value)
            signature = re.sub(r'\s+', '', title + description).casefold()
            if (signature in unique or not description or len(title) > 120 or len(description) > 240
                    or re.search(r'\b(?:bank|account|ifsc|remittance)\b', title, re.I)):
                continue
            unique.add(signature)
            items.append(dict(key='fact:' + fact['id'], title=title, description=description,
                              source='grounded', sourceFactIds=[fact['id']]))
            if len(items) == 4:
                break
        if items:
            preview_content.sections.append(AppearancePreviewSection.model_validate(
                dict(type='featured', heading='At a glance', items=items)))
            if not any(s.type.value == 'featured' and s.visible for s in candidate_config.sections):
                candidate_config.sections = [s for s in candidate_config.sections if s.type.value != 'featured']
                candidate_config.sections.insert(1, PresentationSection(type='featured'))

    if brief and brief.plot_cards and not current.keep_design:
        from app.orchestra.ai.appearance_preview.persistence import collect_preview_facts
        from app.yullo.schemas.appearance_preview import AppearancePreviewSection
        areas = plot_areas(await collect_preview_facts(db, space_id))
        by_id = {row["id"]: row for row in areas}
        picks = [by_id[key] for key in selected_plots if key in by_id]
        if not picks and areas:
            picks = areas if len(areas) <= 4 else [areas[0], areas[1], areas[-2], areas[-1]]
        if picks and "products" not in current.keep_sections:
            cards = AppearancePreviewSection.model_validate({
                "type": "products", "heading": "Plot areas",
                "items": [{"key": "plot:" + row["id"], "title": row["plot"],
                           "description": "Area · " + row["area"], "source": "grounded",
                           "sourceFactIds": [row["id"]]} for row in picks],
            })
            existing = next((s for s in preview_content.sections if s.type.value == "products"), None)
            if existing is None:
                preview_content.sections.append(cards)
            elif all(any(row["plot"].casefold() in item.title.casefold() for row in areas)
                     for item in existing.items):
                existing.items = cards.items
                existing.heading = cards.heading
            if not any(s.type.value == "products" for s in candidate_config.sections):
                candidate_config.sections.insert(1, PresentationSection(type="products"))

    if brief and brief.section == "products" and not current.keep_design and "products" not in current.keep_sections:
        from app.orchestra.ai.appearance_preview.evidence import pricing_table_highlights
        from app.yullo.schemas.appearance_preview import AppearancePreviewSection
        try:
            prices = await pricing_table_highlights(db, space_id)
        except Exception as exc:
            prices = []
            logger.warning("yullo.appearance.price_rows_unavailable", extra={"error_type": type(exc).__name__})
        if prices:
            section = AppearancePreviewSection.model_validate(dict(type="products", heading="Listed prices", items=prices))
            products = next((s for s in preview_content.sections if s.type.value == "products"), None)
            if products:
                titles = {item.title.casefold() for item in products.items}
                available = max(0, 4 - len(products.items))
                additions = [item for item in section.items if item.title.casefold() not in titles][:available]
                if additions and not any(item.key.startswith("plot:") for item in products.items):
                    products.items.extend(additions)
                    products.heading = "Offerings and prices"
            else:
                preview_content.sections.append(section)
            if not any(s.type.value == "products" and s.visible for s in candidate_config.sections):
                candidate_config.sections = [s for s in candidate_config.sections if s.type.value != "products"]
                candidate_config.sections.insert(1, PresentationSection(type="products"))

    portfolio = next((s for s in current.sections if s.type.value == "portfolio"), None)
    if ((first_layout or force) and space.purpose == "creator"
            and current.artwork_source in {"auto", "instagram"}
            and "portfolio" not in current.keep_sections
            and (portfolio.visible if portfolio else not current.keep_design)):
        # A text-only recommendation must not displace the imported feed on rebuild.
        from app.orchestra.ai.appearance_preview.catalog import imported_profile_gallery
        try:
            async with db.begin_nested():
                gallery = await imported_profile_gallery(db, space_id, include_websites=current.artwork_source == "auto")
        except Exception as exc:
            logger.warning("yullo.appearance.creator_gallery_unavailable", extra={"error_type": type(exc).__name__})
            gallery = None
        if gallery:
            preview_content.sections = [gallery, *(s for s in preview_content.sections if s.type != "portfolio")]
            sections = [s for s in candidate_config.sections if s.type.value != "portfolio"]
            if (current.keep_design or current.manual_section_order) and portfolio:
                sections.insert(current.sections.index(portfolio), portfolio)
                candidate_config = candidate_config.model_copy(update={"sections": sections})
            else:
                sections.insert(1, PresentationSection(type="portfolio", variant="grid_3col"))
                candidate_config = candidate_config.model_copy(update={"sections": sections, "landing_emphasis": LandingEmphasis.visual})

    # On first open, lead with the category section only when it has real content.
    # An agency without listings, for example, can still open with its services.
    if first_layout and brief and not current.manual_section_order and any(
        section.type == brief.section and section.items for section in preview_content.sections
    ):
        order = {"identity": 0, brief.section: 1}
        candidate_config = candidate_config.model_copy(update={
            "sections": sorted(candidate_config.sections, key=lambda section: order.get(section.type.value, 2)),
            "landing_emphasis": LandingEmphasis.visual if brief.section == "portfolio" else LandingEmphasis.balanced,
        })

    if ((initialize or force) and not space.is_subspace and not current.keep_design and current.hero.visible
            and not current.keep_sections and not current.manual_section_order
            and current.presentation_source != PresentationSource.owner
            and current.artwork_source in {"auto", "uploads"} and not current.hero.asset_id
            and not current.reader and not current.background_color and not current.accent_color and not current.halo_color):
        from .design_tools import direct_gallery

        try:
            async with db.begin_nested():
                reviewed = await direct_gallery(db, space, candidate_config, preview_content)
            if reviewed:
                candidate_config, preview_content = reviewed
                explanation = "Reviewed the layout and illustrations against your published content."
        except Exception as exc:
            logger.warning("appearance.gallery_review_unavailable", extra={"error_type": type(exc).__name__})

    if not explanation:
        explanation = f"Generated {candidate_config.theme_preset.capitalize()} layout with {len(preview_content.sections)} content sections from Space knowledge."

    # Protected sections stay in their existing draft/live state. They are never reapplied.
    preview_content.sections = [s for s in preview_content.sections if s.type.value not in current.keep_sections]
    return AppearanceRebuildLayoutResponse(
        config=candidate_config,
        previewContent=preview_content,
        explanation=explanation,
        groundedEntityIds=grounded_ids,
    )

