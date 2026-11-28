import uuid

from sqlalchemy import select

from app.core.context import TenantContext
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.security import hash_password
from app.modules.audit import service as audit
from app.modules.auth.permissions import ASSIGNABLE_ROLES, Role
from app.modules.users.models import Membership, User
from app.modules.users.schemas import MemberCreate, MemberOut, MemberUpdate


def to_out(m: Membership) -> MemberOut:
    return MemberOut(
        membership_id=m.id,
        user_id=m.user.id,
        email=m.user.email,
        full_name=m.user.full_name,
        role=m.role,
        is_active=m.is_active,
        created_at=m.created_at,
    )


def list_members(ctx: TenantContext) -> list[Membership]:
    # No explicit tenant filter needed: the session guard scopes Membership automatically.
    stmt = select(Membership).join(Membership.user).order_by(User.full_name)
    return list(ctx.db.scalars(stmt))


def get_member(ctx: TenantContext, membership_id: uuid.UUID) -> Membership:
    member = ctx.db.scalar(select(Membership).where(Membership.id == membership_id))
    if member is None:
        raise NotFound("User not found")
    return member


def _ensure_can_assign(ctx: TenantContext, role: Role) -> None:
    if role not in ASSIGNABLE_ROLES[ctx.role]:
        raise Forbidden(f"Role '{ctx.role.value}' cannot assign role '{role.value}'")


def create_member(ctx: TenantContext, body: MemberCreate) -> Membership:
    _ensure_can_assign(ctx, body.role)
    if ctx.db.scalar(select(User.id).where(User.email == body.email)):
        # Inviting existing accounts into another company is out of scope for the MVP.
        raise Conflict("Email already registered", details={"field": "email"})

    user = User(
        email=body.email, full_name=body.full_name, password_hash=hash_password(body.password)
    )
    member = Membership(user=user, role=body.role)
    ctx.db.add(member)
    ctx.db.flush()
    audit.record(
        ctx.db,
        action="user.created",
        entity_type="membership",
        entity_id=member.id,
        actor_user_id=ctx.user.id,
        details={"email": user.email, "role": body.role},
    )
    ctx.db.commit()
    return member


def update_member(ctx: TenantContext, membership_id: uuid.UUID, body: MemberUpdate) -> Membership:
    member = get_member(ctx, membership_id)
    if member.id == ctx.membership.id:
        raise Forbidden("You cannot change your own role or status")
    # Managing someone requires being allowed to assign their *current* role as well.
    _ensure_can_assign(ctx, member.role)

    changes: dict[str, object] = {}
    if body.role is not None and body.role != member.role:
        _ensure_can_assign(ctx, body.role)
        changes["role"] = {"from": member.role, "to": body.role}
        member.role = body.role
    if body.is_active is not None and body.is_active != member.is_active:
        changes["is_active"] = {"from": member.is_active, "to": body.is_active}
        member.is_active = body.is_active

    if changes:
        audit.record(
            ctx.db,
            action="user.updated",
            entity_type="membership",
            entity_id=member.id,
            actor_user_id=ctx.user.id,
            details=changes,
        )
        ctx.db.commit()
    return member
