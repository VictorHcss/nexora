from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Unauthorized
from app.core.security import create_access_token, hash_password, verify_password
from app.core.tenancy import SKIP_TENANT_FILTER, bind_tenant
from app.modules.audit import service as audit
from app.modules.auth.permissions import Role
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.modules.departments.models import DEFAULT_DEPARTMENTS, Department
from app.modules.tenants.models import Tenant
from app.modules.users.models import Membership, User
from app.shared.types import slugify


def register(db: Session, body: RegisterRequest) -> TokenResponse:
    """Self-service sign-up: creates the company, its owner and the default departments."""
    slug = body.company_slug or slugify(body.company_name)
    if len(slug) < 3:
        raise Conflict("Could not derive a valid slug; provide company_slug")

    if db.scalar(select(User.id).where(User.email == body.email)):
        raise Conflict("Email already registered")
    if db.scalar(select(Tenant.id).where(Tenant.slug == slug)):
        raise Conflict("Company slug already in use", details={"field": "company_slug"})

    tenant = Tenant(name=body.company_name, slug=slug)
    user = User(
        email=body.email, full_name=body.full_name, password_hash=hash_password(body.password)
    )
    try:
        db.add_all([tenant, user])
        db.flush()

        bind_tenant(db, tenant.id)
        db.add(Membership(user_id=user.id, role=Role.OWNER))
        db.add_all(Department(name=name, description=desc) for name, desc in DEFAULT_DEPARTMENTS)
        audit.record(
            db,
            action="tenant.registered",
            entity_type="tenant",
            entity_id=tenant.id,
            actor_user_id=user.id,
        )
        db.commit()
    except IntegrityError as exc:  # concurrent sign-up with the same email/slug
        db.rollback()
        raise Conflict("Email or company slug already in use") from exc

    token, ttl = create_access_token(user_id=user.id, tenant_id=tenant.id)
    return TokenResponse(access_token=token, expires_in=ttl)


def login(db: Session, body: LoginRequest) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == body.email))
    password_ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not password_ok or not user.is_active:
        raise Unauthorized("Invalid email or password")

    # Cross-tenant lookup by design: the user has not chosen a tenant yet.
    rows = db.execute(
        select(Membership, Tenant)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(Membership.user_id == user.id, Membership.is_active, Tenant.is_active)
        .order_by(Tenant.name)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    ).all()
    if body.tenant_slug:
        rows = [r for r in rows if r.Tenant.slug == body.tenant_slug]
    if not rows:
        raise Unauthorized("No active company access for this account")
    if len(rows) > 1:
        raise Conflict(
            "Account belongs to several companies; provide tenant_slug",
            details={"tenants": [{"slug": r.Tenant.slug, "name": r.Tenant.name} for r in rows]},
        )

    tenant = rows[0].Tenant
    bind_tenant(db, tenant.id)
    audit.record(
        db, action="auth.login", entity_type="user", entity_id=user.id, actor_user_id=user.id
    )
    db.commit()
    token, ttl = create_access_token(user_id=user.id, tenant_id=tenant.id)
    return TokenResponse(access_token=token, expires_in=ttl)
