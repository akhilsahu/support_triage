from typing import Annotated, List, Optional, Literal, Any
from pydantic import BaseModel, Field
from uuid import UUID
from app.yullo.schemas.spaces import SUBSPACE_DESCRIPTION_LIMIT, SubspaceFields

class SpaceChatProfile(BaseModel):
    aura_instructions: str = Field(default="", max_length=1000, exclude=True, repr=False)
    subspace_fields: SubspaceFields | None = None
    name: str = Field(default='This Space', max_length=200)
    purpose: str = Field(default='', max_length=50)
    category: str = Field(default='', max_length=100)
    description: str = Field(default='', max_length=SUBSPACE_DESCRIPTION_LIMIT)
    social_links: list[str] = Field(default_factory=list)
    tone: str = 'clear_and_helpful'

class AuraInferenceRequest(BaseModel):
    space_id: UUID
    session_id: str
    runtime_id: str = "default_aura"
    message: str
    request_id: UUID | None = None
    kb_ids: List[UUID] = Field(default_factory=list)
    published_version: Optional[int] = None
    model: Optional[str] = None # e.g. "gpt-4o-mini"
    
class AuraStreamEvent(BaseModel):
    event_type: Literal["status", "delta", "citations", "blocks", "done", "error"]
    data: Any

class AuraInferenceResponse(BaseModel):
    session_id: str
    message: str
    citations: List[dict] = Field(default_factory=list)
    blocks: List[dict] = Field(default_factory=list)
    sufficiency: str


class DraftExchange(BaseModel):
    model_config = {"extra": "forbid"}
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(default="", max_length=800)


class DraftQuestion(BaseModel):
    active_subspace_id: UUID | None = None
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    question: str = Field(min_length=1, max_length=500)
    exchanges: list[DraftExchange] = Field(default_factory=list, max_length=24)
    previous_questions: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=4)


class PreviewQuestion(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    question: str = Field(min_length=1, max_length=500)
