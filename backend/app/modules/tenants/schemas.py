import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.shared.types import Name


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime


class TenantUpdate(BaseModel):
    name: Name
