import uuid

from pydantic import BaseModel

from app.modules.auth.permissions import Permission, Role
from app.modules.tenants.schemas import TenantOut
from app.shared.types import Name, NormalizedEmail, Password, Slug


class RegisterRequest(BaseModel):
    company_name: Name
    company_slug: Slug | None = None
    full_name: Name
    email: NormalizedEmail
    password: Password


class LoginRequest(BaseModel):
    email: NormalizedEmail
    password: str
    tenant_slug: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int


class MeUser(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str


class MeResponse(BaseModel):
    user: MeUser
    tenant: TenantOut
    role: Role
    permissions: list[Permission]
