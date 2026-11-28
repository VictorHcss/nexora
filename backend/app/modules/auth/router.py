from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.context import TenantContext, get_context
from app.core.session import get_db
from app.modules.auth import service
from app.modules.auth.schemas import (
    LoginRequest,
    MeResponse,
    MeUser,
    RegisterRequest,
    TokenResponse,
)
from app.modules.tenants.schemas import TenantOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return service.register(db, body)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return service.login(db, body)


@router.get("/me", response_model=MeResponse)
def me(ctx: TenantContext = Depends(get_context)) -> MeResponse:
    return MeResponse(
        user=MeUser(id=ctx.user.id, email=ctx.user.email, full_name=ctx.user.full_name),
        tenant=TenantOut.model_validate(ctx.tenant),
        role=ctx.role,
        permissions=sorted(ctx.permissions),
    )
