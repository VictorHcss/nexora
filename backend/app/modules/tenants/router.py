from fastapi import APIRouter, Depends

from app.core.context import TenantContext, require
from app.modules.audit import service as audit
from app.modules.auth.permissions import Permission
from app.modules.tenants.schemas import TenantOut, TenantUpdate

router = APIRouter(prefix="/tenant", tags=["tenant"])


@router.get("", response_model=TenantOut)
def get_current_tenant(ctx: TenantContext = Depends(require(Permission.TENANT_READ))) -> TenantOut:
    return ctx.tenant


@router.patch("", response_model=TenantOut)
def update_current_tenant(
    body: TenantUpdate, ctx: TenantContext = Depends(require(Permission.TENANT_MANAGE))
) -> TenantOut:
    previous = ctx.tenant.name
    ctx.tenant.name = body.name
    audit.record(
        ctx.db,
        action="tenant.updated",
        entity_type="tenant",
        entity_id=ctx.tenant_id,
        actor_user_id=ctx.user.id,
        details={"name": {"from": previous, "to": body.name}},
    )
    ctx.db.commit()
    return ctx.tenant
