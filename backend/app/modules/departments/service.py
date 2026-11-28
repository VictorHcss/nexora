import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.context import TenantContext
from app.core.errors import Conflict, NotFound
from app.modules.audit import service as audit
from app.modules.departments.models import Department
from app.modules.departments.schemas import DepartmentCreate, DepartmentUpdate


def list_departments(ctx: TenantContext, include_inactive: bool = True) -> list[Department]:
    stmt = select(Department).order_by(Department.name)
    if not include_inactive:
        stmt = stmt.where(Department.is_active)
    return list(ctx.db.scalars(stmt))


def get_department(ctx: TenantContext, department_id: uuid.UUID) -> Department:
    dept = ctx.db.scalar(select(Department).where(Department.id == department_id))
    if dept is None:
        raise NotFound("Department not found")
    return dept


def _commit_or_conflict(ctx: TenantContext) -> None:
    try:
        ctx.db.commit()
    except IntegrityError as exc:
        ctx.db.rollback()
        raise Conflict(
            "A department with this name already exists", details={"field": "name"}
        ) from exc


def create_department(ctx: TenantContext, body: DepartmentCreate) -> Department:
    dept = Department(name=body.name, description=body.description)
    ctx.db.add(dept)
    try:
        ctx.db.flush()
    except IntegrityError as exc:
        ctx.db.rollback()
        raise Conflict(
            "A department with this name already exists", details={"field": "name"}
        ) from exc
    audit.record(
        ctx.db,
        action="department.created",
        entity_type="department",
        entity_id=dept.id,
        actor_user_id=ctx.user.id,
        details={"name": dept.name},
    )
    _commit_or_conflict(ctx)
    return dept


def update_department(
    ctx: TenantContext, department_id: uuid.UUID, body: DepartmentUpdate
) -> Department:
    dept = get_department(ctx, department_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(dept, field, value)
    if changes:
        audit.record(
            ctx.db,
            action="department.updated",
            entity_type="department",
            entity_id=dept.id,
            actor_user_id=ctx.user.id,
            details=changes,
        )
        _commit_or_conflict(ctx)
    return dept


def delete_department(ctx: TenantContext, department_id: uuid.UUID) -> None:
    dept = get_department(ctx, department_id)
    ctx.db.delete(dept)
    audit.record(
        ctx.db,
        action="department.deleted",
        entity_type="department",
        entity_id=dept.id,
        actor_user_id=ctx.user.id,
        details={"name": dept.name},
    )
    ctx.db.commit()
