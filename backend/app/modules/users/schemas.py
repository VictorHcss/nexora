import uuid
from datetime import datetime

from pydantic import BaseModel

from app.modules.auth.permissions import Role
from app.shared.types import Name, NormalizedEmail, Password


class MemberOut(BaseModel):
    """A user as seen inside the current tenant (membership + identity)."""

    membership_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class MemberCreate(BaseModel):
    email: NormalizedEmail
    full_name: Name
    password: Password
    role: Role = Role.AGENT


class MemberUpdate(BaseModel):
    role: Role | None = None
    is_active: bool | None = None
