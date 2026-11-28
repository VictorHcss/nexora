import uuid

from fastapi import APIRouter, Depends, status

from app.core.context import TenantContext, require
from app.modules.auth.permissions import Permission
from app.modules.users import service
from app.modules.users.schemas import MemberCreate, MemberOut, MemberUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[MemberOut])
def list_users(ctx: TenantContext = Depends(require(Permission.USERS_READ))) -> list[MemberOut]:
    return [service.to_out(m) for m in service.list_members(ctx)]


@router.post("", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def create_user(
    body: MemberCreate, ctx: TenantContext = Depends(require(Permission.USERS_MANAGE))
) -> MemberOut:
    return service.to_out(service.create_member(ctx, body))


@router.get("/{membership_id}", response_model=MemberOut)
def get_user(
    membership_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.USERS_READ))
) -> MemberOut:
    return service.to_out(service.get_member(ctx, membership_id))


@router.patch("/{membership_id}", response_model=MemberOut)
def update_user(
    membership_id: uuid.UUID,
    body: MemberUpdate,
    ctx: TenantContext = Depends(require(Permission.USERS_MANAGE)),
) -> MemberOut:
    return service.to_out(service.update_member(ctx, membership_id, body))
