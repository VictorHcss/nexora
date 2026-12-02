import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.modules.conversations.models import Direction, SenderType

Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


def normalize_origin(value: str) -> str:
    """`https://Loja.com.br/contato` -> `https://loja.com.br`. Only scheme + host + port."""
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"invalid origin: {value!r} (use e.g. https://www.minhaloja.com.br)")
    origin = f"{parts.scheme}://{parts.hostname.lower()}"
    if parts.port:
        origin += f":{parts.port}"
    return origin


class WidgetBase(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    allowed_origins: list[str] = Field(default_factory=list, max_length=20)
    greeting: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    accent_color: Color = "#3b54d9"
    is_active: bool = True

    @field_validator("allowed_origins")
    @classmethod
    def _origins(cls, v: list[str]) -> list[str]:
        return sorted({normalize_origin(o) for o in v if o.strip()})


class WidgetCreate(WidgetBase):
    pass


class WidgetUpdate(WidgetBase):
    pass


class WidgetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    public_key: str
    allowed_origins: list[str]
    greeting: str | None
    accent_color: str
    is_active: bool
    created_at: datetime


class PublicWidgetConfig(BaseModel):
    """What the embedded widget (and the iframe CSP) needs. Nothing tenant-sensitive."""

    name: str
    greeting: str | None
    accent_color: str
    allowed_origins: list[str]


class SessionCreate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None


class SessionOut(BaseModel):
    token: str
    name: str | None


class VisitorMessageIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class VisitorMessageOut(BaseModel):
    """What a visitor sees: no agent ids, statuses or internal errors."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    direction: Direction
    sender_type: SenderType
    body: str | None
    occurred_at: datetime
