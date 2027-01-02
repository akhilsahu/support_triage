from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.yullo.schemas.spaces import SubspaceFields


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class LandingEmphasis(str, Enum):
    balanced = "balanced"
    visual = "visual"
    services = "services"
    local = "local"
    minimal = "minimal"


class Accent(str, Enum):
    yullo = "yullo"
    blue = "blue"
    cyan = "cyan"
    violet = "violet"
    coral = "coral"
    forest = "forest"
    neutral = "neutral"


class BackgroundTreatment(str, Enum):
    soft = "soft"
    light = "light"
    dark = "dark"
    image = "image"


class HeroLayout(str, Enum):
    centered = "centered"
    image_left = "image_left"
    image_right = "image_right"
    image_background = "image_background"


class SectionType(str, Enum):
    identity = "identity"
    services = "services"
    portfolio = "portfolio"
    products = "products"
    location = "location"
    featured = "featured"
    prompt_starters = "prompt_starters"
    upcoming_events = "upcoming_events"


class VisualDensity(str, Enum):
    minimal = "minimal"
    balanced = "balanced"
    expressive = "expressive"


class NetworkIntensity(str, Enum):
    none = "none"
    very_low = "very_low"
    low = "low"


class ContentLayout(str, Enum):
    left = "left"
    center = "center"
    right = "right"
    stretch = "stretch"


class PresentationSource(str, Enum):
    default = "default"
    aura = "aura"
    owner = "owner"


THEME_PRESETS = {
    "clean", "professional", "technical", "warm", "editorial", "visual",
    "bold", "minimal", "personal", "community", "trustworthy",
}


class HeroConfig(StrictModel):
    visible: bool = True
    asset_id: UUID | None = Field(default=None, alias="assetId")
    layout: HeroLayout = HeroLayout.centered


class PresentationSection(StrictModel):
    type: SectionType
    variant: Annotated[str | None, Field(max_length=80)] = None
    visible: bool = True


class ReaderSettings(StrictModel):
    featured: bool | None = None
    opening_page: int = Field(default=1, ge=1, le=10000, alias="openingPage")
    label: str = Field(default="View collection", min_length=1, max_length=80)
    ids: list[UUID] = Field(default_factory=list, max_length=64)


class SectionImage(StrictModel):
    id: UUID
    type: Literal["image"]
    asset_id: UUID = Field(alias="assetId")
    caption: str = Field(default="", max_length=240)


class SectionText(StrictModel):
    id: UUID
    type: Literal["text"]
    text: str = Field(max_length=3000)


class SectionPage(StrictModel):
    id: UUID
    type: Literal["subspace"]
    space_id: UUID = Field(alias="spaceId")


class SectionLink(StrictModel):
    id: UUID
    type: Literal["link"]
    label: str = Field(max_length=120)
    url: HttpUrl

    @field_validator("url")
    @classmethod
    def check_destination(cls, url: HttpUrl) -> HttpUrl:
        if url.username or url.password:
            raise ValueError("Use a link without credentials")
        return url


class SectionCollection(StrictModel):
    id: UUID
    type: Literal["collection"]
    section_id: UUID = Field(alias="sectionId")


SectionItem = Annotated[
    SectionImage | SectionText | SectionPage | SectionLink | SectionCollection, Field(discriminator="type")
]


MAX_SHEET_AXIS = 1000
MAX_SHEET_ITEMS = 1000


class SectionGrid(StrictModel):
    columns: int = Field(ge=1, le=MAX_SHEET_AXIS)
    rows: int = Field(ge=1, le=MAX_SHEET_AXIS)
    cells: dict[int, UUID] = Field(max_length=MAX_SHEET_ITEMS)

    @model_validator(mode="before")
    @classmethod
    def read_original_grid(cls, data):
        # Existing drafts stored one slot per cell, including blank ones.
        if isinstance(data, dict) and isinstance(data.get("cells"), list):
            cells = data["cells"]
            width, height = data.get("columns"), data.get("rows")
            if not isinstance(width, int) or not isinstance(height, int) or len(cells) > 24 or len(cells) != width * height:
                raise ValueError("Invalid grid dimensions")
            return {**data, "cells": {i: value for i, value in enumerate(cells) if value is not None}}
        return data


class ProfileReel(StrictModel):
    url: HttpUrl
    caption: str = Field(min_length=1, max_length=140)

    @field_validator("caption")
    @classmethod
    def check_caption(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Add a caption")
        return value.strip()

    @field_validator("url")
    @classmethod
    def check_reel(cls, url: HttpUrl) -> HttpUrl:
        if url.scheme != "https" or url.username or url.password or url.port != 443:
            raise ValueError("Use a secure video link")
        if url.host in {"instagram.com", "www.instagram.com"}:
            if re.fullmatch(r"/(?:reel|p)/[\w-]+/?", url.path or ""):
                return url
        elif (url.path or "").lower().endswith((".mp4", ".webm", ".m4v", ".ogv")):
            return url
        raise ValueError("Use an Instagram post or direct video link")


class ProfilePin(StrictModel):
    question: str = Field(max_length=100)
    x: int = Field(default=22, ge=0, le=100)
    y: int = Field(default=58, ge=0, le=100)


class CustomSection(StrictModel):
    profile_pin: ProfilePin | None = Field(default=None, alias="profilePin")
    id: UUID
    kind: Literal["gallery", "subspaces", "collection", "text", "custom"]
    grid: SectionGrid | None = None
    title: str = Field(max_length=100)
    description: str = Field(default="", max_length=500)
    layout: Literal["grid", "list", "carousel"] = "grid"
    visible: bool = True
    items: list[SectionItem] = Field(default_factory=list, max_length=MAX_SHEET_ITEMS)

    @model_validator(mode="after")
    def check_content(self):
        allowed = {"gallery": "image", "subspaces": "subspace", "text": "text"}.get(self.kind)
        if allowed and any(item.type != allowed for item in self.items):
            raise ValueError("Item does not belong in this section")
        if len({item.id for item in self.items}) != len(self.items):
            raise ValueError("Duplicate item")
        if self.kind == "custom":
            grid = self.grid
            if not grid or self.layout != "grid" or any(i < 0 or i >= grid.columns * grid.rows for i in grid.cells):
                raise ValueError("Choose a valid grid size")
            occupied = grid.cells.values()
            if len(occupied) != len(self.items) or set(occupied) != {item.id for item in self.items}:
                raise ValueError("Place each item in exactly one box")
        elif len(self.items) > 24:
            raise ValueError("Use up to 24 items in this section")
        elif self.grid is not None or any(isinstance(item, SectionCollection) for item in self.items):
            raise ValueError("Only custom grids can link collections")
        return self


class SpacePresentationConfig(StrictModel):
    reply_style: Literal["default", "friendly", "concise", "detailed"] = Field(default="default", alias="replyStyle")
    reader: ReaderSettings | None = None
    schema_version: Literal[1] = Field(default=1, alias="schemaVersion")
    theme_preset: str = Field(alias="themePreset", min_length=1, max_length=40)
    landing_emphasis: LandingEmphasis = Field(alias="landingEmphasis")
    accent: Accent
    accent_color: str | None = Field(default=None, alias="accentColor", pattern=r"^#[0-9a-fA-F]{6}$")
    background_color: str | None = Field(default=None, alias="backgroundColor", pattern=r"^#[0-9a-fA-F]{6}$")
    halo_color: str | None = Field(default=None, alias="haloColor", pattern=r"^#[0-9a-fA-F]{6}$")
    artwork_source: Literal["auto", "instagram", "uploads", "links", "none"] = Field(default="auto", alias="artworkSource")
    reviews_enabled: bool = Field(default=False, alias="reviewsEnabled")
    chat_style: Literal["classic", "bubbles", "showcase", "profile", "profile2", "products"] = Field(default="classic", alias="chatStyle")
    profile_cover_mode: Literal["auto", "cover", "portrait", "graphic"] = Field(default="auto", alias="profileCoverMode")
    profile_action: Literal["auto", "link", "booking", "ask", "reel"] = Field(default="auto", alias="profileAction")
    profile_reel: ProfileReel | None = Field(default=None, alias="profileReel")
    profile_image_position: int = Field(default=21, alias="profileImagePosition", ge=0, le=100)
    canvas_pattern: Literal["plain", "dots", "grid", "lines"] = Field(default="plain", alias="canvasPattern")
    show_subspaces: bool = Field(default=False, alias="showSubspaces")
    dynamic_posts: bool = Field(default=False, alias="dynamicPosts")
    keep_design: bool = Field(default=False, alias="keepDesign")
    keep_sections: list[SectionType] = Field(default_factory=list, alias="keepSections", max_length=8)
    manual_section_order: bool = Field(default=False, alias="manualSectionOrder")
    heading_font: Literal["theme", "sans", "serif", "mono"] = Field(default="theme", alias="headingFont")
    card_corners: Literal["theme", "square", "soft", "round"] = Field(default="theme", alias="cardCorners")
    gallery_layout: Literal["collage", "pairs", "stack"] = Field(default="collage", alias="galleryLayout")
    sampled_colors: dict[Literal['background_color', 'halo_color', 'accent_color'], Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]] = Field(default_factory=dict, alias="sampledColors")
    gallery_video_ids: list[UUID] | None = Field(default=None, alias="galleryVideoIds", max_length=32)
    background_treatment: BackgroundTreatment = Field(alias="backgroundTreatment")
    hero: HeroConfig = Field(default_factory=HeroConfig)
    custom_sections: list[CustomSection] = Field(default_factory=list, alias="customSections", max_length=16)
    sections: list[PresentationSection]
    content_layout: ContentLayout = Field(default=ContentLayout.center, alias="contentLayout")
    visual_density: VisualDensity = Field(alias="visualDensity")
    network_intensity: NetworkIntensity = Field(alias="networkIntensity")
    presentation_source: PresentationSource = Field(alias="presentationSource")

    @field_validator("theme_preset")
    @classmethod
    def validate_theme_preset(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in THEME_PRESETS:
            raise ValueError("Unsupported theme preset")
        return normalized

    @model_validator(mode="after")
    def validate_sections(self):
        if len({section.id for section in self.custom_sections}) != len(self.custom_sections):
            raise ValueError("Duplicate custom section")
        collections = {section.id for section in self.custom_sections if section.kind == "collection"}
        if any(
            isinstance(item, SectionCollection) and item.section_id not in collections
            for section in self.custom_sections for item in section.items
        ):
            raise ValueError("Choose a collection on this page")
        section_types = [section.type for section in self.sections]
        if len(section_types) != len(set(section_types)):
            raise ValueError("Presentation sections must be unique")
        if SectionType.identity not in section_types:
            raise ValueError("Identity section is required")
        if self.chat_style == "products" and SectionType.products not in section_types:
            self.sections.insert(section_types.index(SectionType.identity) + 1, PresentationSection(type=SectionType.products))
        if SectionType.upcoming_events not in section_types:
            index = section_types.index(SectionType.identity) + 1
            self.sections.insert(index, PresentationSection(type=SectionType.upcoming_events))
        return self


class AppearanceUpdateRequest(StrictModel):
    config: SpacePresentationConfig
    expected_revision: int = Field(alias="expectedRevision", ge=1)
    discard_editor_draft: bool = Field(default=False, alias="discardEditorDraft")


class AppearanceCommandRequest(StrictModel):
    instruction: str = Field(min_length=2, max_length=500)
    current_config: SpacePresentationConfig = Field(alias="currentConfig")


class AppearanceCandidateResponse(StrictModel):
    plot_fact_ids: list[str] = Field(default_factory=list, exclude=True)
    config: SpacePresentationConfig
    explanation: str = Field(max_length=240)
    changed_paths: list[str] = Field(default_factory=list, alias="changedPaths")


class PageAction(StrictModel):
    id: str
    label: str
    url: str


class PreviewPageAction(PageAction):
    visible_on_page: bool = Field(alias="visibleOnPage")


class SpacePageDetails(StrictModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_remote: bool = Field(default=False, alias="isRemote")
    space_type: str = Field(default="space", alias="spaceType")
    type_label: str | None = Field(default=None, alias="typeLabel")
    starts_at: str | None = Field(default=None, alias="startsAt")
    ends_at: str | None = Field(default=None, alias="endsAt")
    location_label: str | None = Field(default=None, alias="locationLabel")
    location_url: str | None = Field(default=None, alias="locationUrl")


class SubspaceCard(StrictModel):
    id: UUID | None = None
    title: str
    url: str
    label: str
    image_url: str | None = Field(alias="imageUrl")


class RecentPost(StrictModel):
    id: UUID
    title: str
    url: str
    excerpt: str
    image_url: str | None = Field(alias="imageUrl")
    published_at: datetime | None = Field(alias="publishedAt")


class UpcomingEvent(StrictModel):
    title: str
    url: str
    cover_url: str | None = None
    starts_at: str
    location: dict[str, str] | None = None
    is_remote: bool | None = None


class GalleryVideo(StrictModel):
    id: str
    title: str
    url: str
    poster: str | None = None
    source_url: str = Field(alias="sourceUrl")


class ReaderResource(StrictModel):
    public_resource: bool | None = None
    resource_revision: int | None = None
    source_version: int | None = None
    page_count: int | None = Field(default=None, alias="pageCount", ge=1)
    id: str
    title: str
    kind: Literal["pdf", "image"]
    href: str


class CatalogProduct(StrictModel):
    id: UUID
    name: str
    category: str | None = None
    description: str | None = None
    price: str | None = None
    currency: str | None = None
    photos: list[str]
    buy_url: str = Field(alias="buyUrl")
    similar: bool = False


class AppearanceSpaceSummary(StrictModel):
    catalog: list[CatalogProduct] = Field(default_factory=list)
    dining_media: dict = Field(default_factory=dict, alias="diningMedia")
    reader_resources: list[ReaderResource] = Field(default_factory=list, alias="readerResources")
    gallery_videos: list[GalleryVideo] = Field(default_factory=list, alias="galleryVideos")
    preview_page_details: SpacePageDetails | None = Field(default=None, alias="previewPageDetails")
    section_pages: list[SubspaceCard] = Field(default_factory=list, alias="sectionPages")
    subspace_cards: list[SubspaceCard] = Field(default_factory=list, alias="subspaceCards")
    recent_posts: list[RecentPost] = Field(default_factory=list, alias="recentPosts")
    social_links: list[str] = Field(default_factory=list, alias="socialLinks")
    profile_link_labels: dict[str, str] = Field(default_factory=dict, alias="profileLinkLabels")
    upcoming_events: list[UpcomingEvent] = Field(default_factory=list, alias="upcomingEvents")
    preview_booking_links: list[PreviewPageAction] = Field(default_factory=list, alias="previewBookingLinks")
    prompt_starters: list[str] = Field(default_factory=list, alias="promptStarters")
    booking_links: list[PageAction] = Field(default_factory=list, alias="bookingLinks")
    page_details: SpacePageDetails | None = Field(default=None, alias="pageDetails")
    subspace_fields: SubspaceFields | None = Field(default=None, alias="subspaceFields")
    is_subspace: bool = Field(default=False, alias="isSubspace")
    id: UUID
    display_name: str = Field(alias="displayName")
    slug: str
    status: str
    purpose: str
    category: str | None = None
    description: str | None = None
    logo_url: str | None = Field(default=None, alias="logoUrl")


class AppearanceAssetResponse(StrictModel):
    id: UUID
    filename: str
    mime_type: str = Field(alias="mimeType")
    byte_size: int = Field(alias="byteSize")
    width: int
    height: int
    alt_text: str | None = Field(default=None, alias="altText")
    url: str
    thumbnail_url: str = Field(alias="thumbnailUrl")
    source_type: Literal["upload", "extracted"] = Field(default="upload", alias="sourceType")


class AppearanceAssetUpdateRequest(StrictModel):
    alt_text: str | None = Field(default=None, alias="altText", max_length=300)


class AppearanceResponse(StrictModel):
    space: AppearanceSpaceSummary
    published_config: SpacePresentationConfig = Field(alias="publishedConfig")
    effective_config: SpacePresentationConfig = Field(alias="effectiveConfig")
    recommendation: AppearanceCandidateResponse | None = None
    assets: list[AppearanceAssetResponse] = Field(default_factory=list)
    revision: int


PURPOSE_PRESETS: dict[str, tuple[str, ...]] = {
    "business": ("clean", "professional", "technical", "warm"),
    "creator": ("editorial", "visual", "bold", "warm"),
    "person": ("minimal", "personal", "editorial", "professional"),
    "organization": ("community", "trustworthy", "editorial", "bold"),
}


def default_presentation_config(purpose: str | None, *, is_subspace: bool = False) -> SpacePresentationConfig:
    normalized = (purpose or "business").lower()
    if normalized not in PURPOSE_PRESETS:
        normalized = "business"
    defaults = {
        "business": ("clean", LandingEmphasis.services),
        "creator": ("editorial", LandingEmphasis.visual),
        "person": ("minimal", LandingEmphasis.minimal),
        "organization": ("community", LandingEmphasis.balanced),
    }
    theme, emphasis = defaults[normalized]
    return SpacePresentationConfig(
        themePreset=theme,
        landingEmphasis=emphasis,
        accent=Accent.yullo,
        backgroundTreatment=BackgroundTreatment.soft,
        hero=HeroConfig(layout=HeroLayout.image_left if is_subspace else HeroLayout.centered),
        contentLayout=ContentLayout.left if is_subspace else ContentLayout.center,
        sections=[
            PresentationSection(type=SectionType.identity),
            PresentationSection(type=SectionType.services),
            PresentationSection(type=SectionType.portfolio),
            PresentationSection(type=SectionType.location),
            PresentationSection(type=SectionType.prompt_starters),
        ],
        visualDensity=VisualDensity.balanced,
        networkIntensity=NetworkIntensity.very_low,
        presentationSource=PresentationSource.default,
    )
