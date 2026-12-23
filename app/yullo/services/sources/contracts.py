from typing import Optional, Literal, Union
from uuid import UUID
from pydantic import BaseModel, Field, StrictBool, field_validator

class SourceUseOptions(BaseModel):
    ingest: StrictBool = True
    public_resource: StrictBool = False


class TextSourceInput(SourceUseOptions):
    source_type: Literal["text"] = "text"
    title: str
    text: str

class UrlSourceInput(SourceUseOptions):
    source_type: Literal["url"] = "url"
    url: str
    title: Optional[str] = None

    @field_validator("url")
    @classmethod
    def valid_url(cls, value: str) -> str:
        from urllib.parse import urlsplit
        value = value.strip()
        if "://" not in value:
            value = f"https://{value}"
        try:
            parsed = urlsplit(value)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname
                    or parsed.username or parsed.password or any(char.isspace() or ord(char) < 32 for char in value)):
                raise ValueError()
            _ = parsed.port
        except ValueError:
            raise ValueError("Use a valid HTTP or HTTPS link without embedded credentials") from None
        return value

class FileSourceInput(SourceUseOptions):
    source_type: Literal["file"] = "file"
    title: str
    blob_key: str
    mime_type: str
    image_mode: Literal['text', 'visual'] = 'text'
    image_context: str = Field(default='', max_length=10000)
    image_caption: str = Field(default='', max_length=2000)
    collection_id: UUID | None = None
    collection_title: str = Field(default='', max_length=200)
    image_order: int = Field(default=0, ge=0, le=9)

SourceInput = Union[TextSourceInput, UrlSourceInput, FileSourceInput]

class SourceAccepted(BaseModel):
    item_id: UUID
    job_id: UUID
    source_version: int
    status: Literal["queued", "uploaded", "stored"] = "uploaded"
