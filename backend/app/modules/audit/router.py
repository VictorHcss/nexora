from fastapi import APIRouter, Depends, Query

from app.core.context import TenantContext, require
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut
from app.modules.auth.permissions import Permission

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(require(Permission.AUDIT_READ)),
) -> list[AuditLogOut]:
    return service.list_recent(ctx.db, limit=limit)
