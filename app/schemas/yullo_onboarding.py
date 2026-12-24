from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime
import uuid
from app.yullo.services.sources.contracts import SourceUseOptions, UrlSourceInput

class SpaceSourceResponse(BaseModel):
    image: Optional[Dict[str, Any]] = None
    public_resource: bool = False
    resource_revision: int = 0
    id: uuid.UUID
    source_type: str
    content_ref: str
    status: str
    title: Optional[str] = None
    facts: List[Dict[str, Any]] = []
    target_badges: List[str] = ["About", "Category", "Aura knowledge"]
    preview_excerpt: Optional[str] = None
    page_count: Optional[int] = None
    chunk_count: Optional[int] = None
    # Legacy API name for source enable/pause; fact approval is per KBFact.
    is_confirmed: bool = True
    is_scanned: Optional[bool] = False
    prompt_version: Optional[str] = "v1"
    source_version: Optional[int] = 1
    file_edition: int = 1
    error_msg: Optional[str] = None
    progress: Optional[int] = None
    stage: Optional[str] = None
    eta_seconds: Optional[int] = None
    fact_extraction_status: Optional[str] = None
    fact_extraction_error: Optional[str] = None
    entity_extraction_status: Optional[str] = None
    entity_extraction_error: Optional[str] = None
    favicon_url: Optional[str] = None
    preview_image_url: Optional[str] = None
    assets: Optional[Dict[str, Any]] = None
    created_at: datetime

    class Config:
        from_attributes = True

class SourceUpdateRequest(BaseModel):
    # Source activity only. This never approves facts or reruns ingestion.
    is_confirmed: Optional[bool] = None


class SourceDeleteRequest(BaseModel):
    derived_data: Literal["purge", "retain_for_review"] = "purge"
    expected_source_version: Optional[int] = Field(None, ge=1)

class OnboardingProfileInputs(BaseModel):
    """Owner-only unfinished inputs; never authority for public profile fields."""
    custom_handle: bool | None = None
    handle: str = Field("", max_length=50, pattern=r"^[a-z0-9_-]*$")
    website: str = Field("", max_length=500)
    presence: Literal["", "online", "physical", "both", "mobile"] = ""

    model_config = {"extra": "forbid"}


class DraftSpaceResponse(BaseModel):
    id: uuid.UUID
    purpose: Optional[str]
    name: str # maps to Space.display_name
    handle: str # maps to Space.slug
    image_url: Optional[str] # maps to Space.logo_url
    current_step: str
    status: str
    sources: List[SpaceSourceResponse] = []
    profile_inputs: OnboardingProfileInputs | None = None

    class Config:
        from_attributes = True

class OnboardingDraftCreate(BaseModel):
    keep_draft_id: uuid.UUID | None = None
    purpose: str = Field(..., description="person | creator | business | organization")

class OnboardingDraftUpdate(BaseModel):
    space_id: uuid.UUID | None = None
    name: Optional[str] = None
    purpose: Optional[str] = None
    handle: Optional[str] = None
    description: Optional[str] = None
    description_source: Optional[str] = None
    category: Optional[str] = None
    category_source: Optional[str] = None
    logo_url: Optional[str] = None
    image_url: Optional[str] = None
    profile_inputs: OnboardingProfileInputs | None = None

class HandleValidateRequest(BaseModel):
    space_id: uuid.UUID | None = None
    handle: str

class HandleValidateResponse(BaseModel):
    valid: bool
    reason: Optional[str] = None

class SourceUrlRequest(SourceUseOptions):
    space_id: Optional[uuid.UUID] = None
    url: str
    title: Optional[str] = None
    source_type: str = Field("website", description="website | instagram | linkedin | youtube | other")
    background: bool = False

    @field_validator("url")
    @classmethod
    def valid_source_url(cls, value: str) -> str:
        return UrlSourceInput(url=value).url

class SourceTextRequest(SourceUseOptions):
    space_id: Optional[uuid.UUID] = None
    text: str
    title: Optional[str] = None

class LaunchRequest(BaseModel):
    # Optional for compatibility with the existing onboarding client.
    space_id: Optional[uuid.UUID] = None


class PreviewRequest(BaseModel):
    regenerate: bool = False

class IdentityClaim(BaseModel):
    text: str
    source_id: str
    evidence_excerpt: str

class IdentitySuggestion(BaseModel):
    status: str = Field("ready", description="ready | insufficient_context | needs_clarification | unavailable")
    description: Optional[str] = None
    category: Optional[str] = None
    claims: List[IdentityClaim] = []
    clarification: Optional[str] = None

class GenerateSummaryRequest(BaseModel):
    space_id: Optional[uuid.UUID] = None
    name: Optional[str] = Field(None, max_length=200)
    website: Optional[str] = Field(None, max_length=500)
    purpose: Optional[Literal["person", "creator", "business", "organization"]] = None
    category: Optional[str] = Field(None, max_length=100)
    category_source: Optional[Literal["owner", "aura"]] = None
    presence: Optional[Literal["online", "physical", "both", "mobile"]] = None
    description: Optional[str] = Field(None, max_length=4000)
    description_source: Optional[Literal["owner", "aura"]] = None
    sources: Optional[List[dict]] = None
    history: Optional[List[Dict[str, str]]] = None
    user_message: Optional[str] = None

class GenerateSummaryResponse(BaseModel):
    status: str = Field(..., description="ready | insufficient_context | needs_clarification | unavailable")
    description: Optional[str] = None
    category: Optional[str] = None
    claims: List[IdentityClaim] = []
    clarification: Optional[str] = None
    candidate_match: Optional[Dict[str, Any]] = None
    prompt_version: str = "identity-v2"
    input_fingerprint: Optional[str] = None
    context_version: int = 1
