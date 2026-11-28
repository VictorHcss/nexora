import uuid

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.context import TenantContext, require
from app.modules.auth.permissions import Permission
from app.modules.departments import service
from app.modules.departments.schemas import DepartmentCreate, DepartmentOut, DepartmentUpdate

router = APIRouter(prefix="/departments", tags=["departments"])


@router.get("", response_model=list[DepartmentOut])
def list_departments(
    include_inactive: bool = Query(True),
    ctx: TenantContext = Depends(require(Permission.DEPARTMENTS_READ)),
) -> list[DepartmentOut]:
    return service.list_departments(ctx, include_inactive=include_inactive)


@router.post("", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    body: DepartmentCreate, ctx: TenantContext = Depends(require(Permission.DEPARTMENTS_MANAGE))
) -> DepartmentOut:
    return service.create_department(ctx, body)


@router.get("/{department_id}", response_model=DepartmentOut)
def get_department(
    department_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.DEPARTMENTS_READ))
) -> DepartmentOut:
    return service.get_department(ctx, department_id)


@router.patch("/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: uuid.UUID,
    body: DepartmentUpdate,
    ctx: TenantContext = Depends(require(Permission.DEPARTMENTS_MANAGE)),
) -> DepartmentOut:
    return service.update_department(ctx, department_id, body)


@router.delete("/{department_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_department(
    department_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.DEPARTMENTS_MANAGE))
) -> Response:
    service.delete_department(ctx, department_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
