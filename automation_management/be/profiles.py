"""Curated starter content for managed Spaces, independent of scheduled post generation."""
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from uuid import uuid5

import fitz
from fastapi import HTTPException, UploadFile
from sqlalchemy import select

from app.models.space import Space
from app.models.yullo_config import YulloConfig
from app.models.yullo_space import YulloSpace
from app.orchestra.ai.appearance_preview.asset_persistence import upload_asset
from app.orchestra.ai.appearance_preview.persistence import (
    apply_appearance_preview_section,
    update_appearance,
)
from app.orchestra.ai.ingestion.storage import put
from app.yullo.schemas.appearance import (
    Accent,
    AppearanceUpdateRequest,
    HeroConfig,
    default_presentation_config,
)
from app.yullo.schemas.appearance_preview import AppearancePreviewItem, AppearancePreviewSection
from app.yullo.schemas.forms.identity import IdentityFormUpdate
from app.yullo.services.entities.contracts import EntityCommand
from app.yullo.services.entities.service import create_owner_entity
from app.yullo.services.persistence.identity import update_identity
from app.yullo.services.sources.contracts import FileSourceInput, TextSourceInput, UrlSourceInput
from app.yullo.services.sources.service import SourceService

from .config import BIOS, PROFILES
from .providers import SOURCES

# Photos from https://images.unsplash.com/photo-{id} under https://unsplash.com/license
ASSETS = Path(__file__).with_name("assets")
GUIDES = {
    "photography": (
        "Three ways to frame a photograph",
        "coral",
        "1470770841072-f978cf4d019e",
        "https://commons.wikimedia.org/wiki/Commons:Featured_pictures",
        [
            (
                "1500530855697-b586d89ba3ee",
                "Follow the lines",
                "Trace the road from the bottom edge to the pass. Try moving your camera sideways. Where do the lines meet now?",
            ),
            (
                "1500534623283-312aade485b7",
                "Make light the subject",
                "Notice how the hills turn into layers against the sky. Compare a centered horizon with one near the lower third.",
            ),
            (
                "1516035069371-29a1b244cc32",
                "Work with negative space",
                "Set one object against a simple background. Take a second frame with more room around it and compare where your eye rests.",
            ),
        ],
    ),
    "education": (
        "A first project in computing",
        "blue",
        "1516321318423-f06f85e504b3",
        SOURCES["education"]["Python"],
        [
            (
                "1515879218367-8466d910aaa4",
                "Write a Python loop",
                "Start with the list [2, 4, 6]. Set a total to zero and add each value in turn. Print the total after each step. The last value should be 12.",
            ),
            (
                "1509228468518-180dd4864904",
                "Turn a problem into equations",
                "Two notebooks and a pen cost 9. One notebook and a pen cost 5. Subtract the second equation from the first. What does a notebook cost?",
            ),
            (
                "1518770660439-4636190af475",
                "Think like a debugger",
                "A sensor returns [3, 0, 5]. What happens if your program divides 10 by each reading? Decide how to handle zero before running the loop.",
            ),
        ],
    ),
    "fitness": (
        "Movement in everyday life",
        "forest",
        "1502904550040-7534597429ae",
        SOURCES["fitness"]["Physical activity"],
        [
            (
                "1473448912268-2022ce9509d8",
                "Find a route you enjoy",
                "Walking or wheeling for transport counts as physical activity. Think of a familiar, accessible route that fits into your day.",
            ),
            (
                "1476480862126-209bfaa8edc8",
                "Notice everyday activity",
                "Movement at work, at home and while travelling all counts. Which parts of your usual day already involve movement?",
            ),
            (
                "1518611012118-696072aa579a",
                "Explore strength activities",
                "Muscle-strengthening activity is part of WHO guidance. Ask about the general recommendations for adults or read the linked fact sheet.",
            ),
        ],
    ),
}


# Keep branding and presentation choices here. The public renderer only knows layout variants.
MARKS = {
    "travel": (
        '<rect width="96" height="96" rx="22" fill="#123d41"/>'
        '<circle cx="63" cy="29" r="15" fill="#ffa161"/>'
        '<path fill="#faedce" d="M5 68 35 21 54 52 68 39 91 68H62L35 39 17 68Z"/>'
        '<path fill="#88d5bd" d="M30 69h27L35 87H17l25-13z"/>'
    ),
    "photography": (
        '<rect width="96" height="96" fill="#141c21"/>'
        '<circle cx="48" cy="48" r="34" fill="#f5d4a0"/>'
        '<circle cx="48" cy="48" r="24" fill="#192328"/>'
        '<circle cx="42" cy="42" r="13" fill="#f98152"/>'
        '<circle cx="58" cy="31" r="6" fill="#fff9e1"/>'
    ),
    "education": (
        '<rect width="96" height="96" fill="#ffcd56"/>'
        '<path fill="#202e56" d="M18 23l27 8v46l-27-9zm33 8 27-8v45l-27 9z"/>'
        '<path fill="#fffaf0" d="M57 25l15-11v47L57 70z"/>'
    ),
    "fitness": (
        '<rect width="96" height="96" fill="#142e25"/>'
        '<path fill="#c5ff54" d="M36 16h48L73 34H45L24 78H5zm10 26h24L59 60H37z"/>'
        '<circle cx="64" cy="73" r="9" fill="#ff7756"/>'
    ),
}


def logo(kind):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" width="96" height="96">{MARKS[kind]}</svg>'
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


def profile_design(kind, cover_id):
    options = {
        "photography": dict(
            theme_preset="editorial",
            background_color="#141A1E",
            heading_font="serif",
            card_corners="square",
            visual_density="expressive",
        ),
        "education": dict(
            theme_preset="technical",
            background_color="#F9F7EF",
            gallery_layout="stack",
            content_layout="left",
            card_corners="soft",
        ),
        "fitness": dict(
            theme_preset="bold",
            background_color="#F1F7EB",
            content_layout="stretch",
            card_corners="round",
            visual_density="expressive",
        ),
    }
    variant, layout = {
        "photography": ("exhibition", "image_background"),
        "education": ("syllabus", "image_right"),
        "fitness": ("panorama", "image_left"),
    }[kind]
    base = default_presentation_config("creator")
    for section in base.sections:
        if section.type == "identity":
            section.variant = variant
    return type(base).model_validate(
        {
            **base.model_dump(),
            **options[kind],
            "network_intensity": "none",
            "accent": Accent(GUIDES[kind][1]),
            "hero": HeroConfig(assetId=cover_id, layout=layout),
        }
    )


def guide_pdf(kind):
    heading, _, _, url, cards = GUIDES[kind]
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((44, 54), PROFILES[kind][0].upper() + "    /    FIELD GUIDE", fontsize=11)
        page.insert_text((44, 98), heading, fontsize=23, fontname="hebo")
        for i, (photo, title, body) in enumerate(cards):
            y = 138 + i * 184
            page.insert_image(fitz.Rect(44, y, 201, y + 145), filename=str(ASSETS / f"{photo}.jpg"))
            page.insert_text((224, y + 24), title, fontsize=15, fontname="hebo")
            page.insert_textbox(
                fitz.Rect(224, y + 40, 548, y + 150), body, fontsize=12, lineheight=1.4
            )
        page.insert_text((44, 724), "Further reading", fontname="hebo")
        rect = fitz.Rect(44, 738, 550, 788)
        page.insert_textbox(rect, url, fontsize=9, color=(0.1, 0.3, 0.6))
        page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": url})
        page.insert_text((44, 808), "AI-assisted guide   /   Photography via Unsplash", fontsize=9)
        return pdf.tobytes(deflate=True)


async def setup_profile(db, bot, expected_revision):
    scope = dict(user_id=bot.owner_id, space_id=bot.id)
    space = await db.scalar(
        select(Space)
        .where(Space.id == bot.id, Space.product == "yullo", Space.owner_user_id == bot.owner_id)
        .with_for_update()
    )
    parent = await db.get(YulloSpace, bot.id, with_for_update=True)
    config = await db.get(YulloConfig, bot.id, with_for_update=True)
    if not space or not config or not parent:
        raise HTTPException(404, "Profile unavailable.")
    settings = config.settings or {}
    if parent.parent_space_id or parent.context_version != expected_revision:
        raise HTTPException(409, "Profile changed. Refresh before setup.")
    if parent.appearance_config or any(
        settings.get(k)
        for k in (
            "appearance_editor_draft",
            "appearance_initialized",
            "appearance_applied_sections",
        )
    ):
        raise HTTPException(409, "This profile already has a design.")
    kind = bot.kind
    bio = settings.get("identity", {}).get("description")
    await update_identity(
        db,
        bot.id,
        bot.owner_id,
        IdentityFormUpdate(
            expected_revision=expected_revision,
            generate_missing_category=False,
            logo_url=None if space.logo_url else logo(kind),
            description=BIOS[kind] if not bio or bio == "AI-managed · " + BIOS[kind] else None,
        ),
    )

    async def asset(photo):
        path = ASSETS / f"{photo}.jpg"
        return await upload_asset(
            db, **scope, upload=UploadFile(file=BytesIO(path.read_bytes()), filename=path.name)
        )

    if kind == "travel":
        return await setup_travel(db, scope)
    heading, _, cover, link, cards = GUIDES[kind]
    design = profile_design(kind, (await asset(cover)).id)
    items = []
    for photo, title, body in cards:
        entity = await create_owner_entity(
            db,
            **scope,
            command=EntityCommand(
                identity_key="guide:" + photo,
                entity_type="portfolio_item",
                is_public=True,
                payload_json={"title": title, "description": body},
            ),
        )
        items.append(
            AppearancePreviewItem(
                key=f"portfolio:{entity.id}",
                title=title,
                description=body,
                source="grounded",
                sourceEntityId=str(entity.id),
                assetId=str((await asset(photo)).id),
            )
        )
    await update_appearance(
        db,
        **scope,
        request=AppearanceUpdateRequest(config=design, expectedRevision=parent.context_version),
    )
    await apply_appearance_preview_section(
        db,
        **scope,
        section=AppearancePreviewSection(type="portfolio", heading=heading, items=items),
    )
    blob = await put(
        space_id=bot.id,
        key="starter-guide.pdf",
        body=guide_pdf(kind),
        content_type="application/pdf",
    )
    jobs = []
    for key, command in [
        (
            "guide",
            FileSourceInput(
                title=heading + ".pdf",
                blob_key=blob,
                mime_type="application/pdf",
                public_resource=True,
            ),
        ),
        ("reading", UrlSourceInput(url=link, public_resource=True)),
    ]:
        accepted = await SourceService().accept_source(
            db, **scope, command=command, idempotency_key=uuid5(bot.id, key)
        )
        jobs.append(accepted.job_id)
    return jobs


async def setup_travel(db, scope):
    from . import travel

    notes = [travel.NOTES]
    for code, (title, state, body, credit) in travel.PARKS.items():
        link = travel.LINKS[title]
        notes.append(f"{title}, {state}. {body} Official guide: {link} Photo: {credit}.")
        await upload_asset(
            db,
            **scope,
            upload=UploadFile(
                file=BytesIO((travel.PHOTOS / f"{code}.jpg").read_bytes()), filename=f"{title}.jpg"
            ),
        )
        await create_owner_entity(
            db,
            **scope,
            command=EntityCommand(
                identity_key="guide:" + code,
                entity_type="portfolio_item",
                is_public=True,
                payload_json={
                    "title": title,
                    "description": f"{state} · {body}",
                    "project_url": link,
                },
            ),
        )
    sid = scope["space_id"]
    blob = await put(
        space_id=sid, key="parks.pdf", body=travel.guide_pdf(), content_type="application/pdf"
    )
    jobs = []
    for key, command in [
        (
            "guide",
            FileSourceInput(
                title="Wander Notes - Eight national parks.pdf",
                blob_key=blob,
                mime_type="application/pdf",
                public_resource=True,
            ),
        ),
        (
            "planning",
            TextSourceInput(
                title="Trip planning, park guides and reservations", text="\n\n".join(notes)
            ),
        ),
    ]:
        accepted = await SourceService().accept_source(
            db, **scope, command=command, idempotency_key=uuid5(sid, key)
        )
        jobs.append(accepted.job_id)
    return jobs
