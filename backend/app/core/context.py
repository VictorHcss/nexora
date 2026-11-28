"""Request context: who is calling and on behalf of which tenant.

The tenant is derived *only* from the verified access token, and the membership is
re-checked against the database on every request, so revoking a membership or
deactivating a user/tenant takes effect immediately. Clients never send tenant_id.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, Unauthorized
from app.core.security import InvalidToken, decode_access_token
from app.core.session import get_db
from app.core.tenancy import SKIP_TENANT_FILTER, bind_tenant
from app.modules.auth.permissions import Permission, Role, permissions_for
from app.modules.tenants.models import Tenant
from app.modules.users.models import Membership, User

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class TenantContext:
    db: Session
    user: User
    tenant: Tenant
    membership: Membership

    @property
    def tenant_id(self) -> uuid.UUID:
        return self.tenant.id

    @property
    def role(self) -> Role:
        return self.membership.role

    @property
    def permissions(self) -> frozenset[Permission]:
        return permissions_for(self.role)

    def has(self, permission: Permission) -> bool:
        return permission in self.permissions


def get_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> TenantContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("Missing bearer token")
    try:
        user_id, tenant_id = decode_access_token(credentials.credentials)
    except InvalidToken as exc:
        raise Unauthorized("Invalid or expired token") from exc

    # Resolving the membership is the one step that runs before a tenant is bound.
    row = db.execute(
        select(Membership, Tenant)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(Membership.user_id == user_id, Membership.tenant_id == tenant_id)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    ).one_or_none()
    if row is None:
        raise Unauthorized("Membership not found")
    membership, tenant = row
    if not (membership.is_active and membership.user.is_active and tenant.is_active):
        raise Unauthorized("Account is inactive")

    bind_tenant(db, tenant.id)
    return TenantContext(db=db, user=membership.user, tenant=tenant, membership=membership)


def require(permission: Permission) -> Callable[..., TenantContext]:
    """Dependency factory: `ctx: TenantContext = Depends(require(Permission.X))`."""

    def _dependency(ctx: TenantContext = Depends(get_context)) -> TenantContext:
        if not ctx.has(permission):
            raise Forbidden(f"Missing permission: {permission.value}")
        return ctx

    return _dependency
