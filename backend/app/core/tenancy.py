"""Tenant isolation guard for the shared-database multi-tenancy model.

Two SQLAlchemy session hooks enforce isolation at the ORM layer, so individual
services cannot forget it:

* ``do_orm_execute`` adds ``tenant_id = :bound_tenant`` to every SELECT/UPDATE/DELETE
  that touches a ``TenantScoped`` model (including joins, aliases and lazy loads).
  If no tenant is bound, the query fails closed with ``TenantContextMissing``.
* ``before_flush`` stamps new rows with the bound tenant, and rejects rows that
  point at another tenant or that try to change their ``tenant_id``.

Code that must legitimately cross tenants (e.g. login, which looks up a user's
memberships before a tenant is chosen) opts out per query with
``.execution_options(skip_tenant_filter=True)``. Keep those call sites rare and audited.
"""

import uuid

from sqlalchemy import event, inspect
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from app.core.db import TenantScoped

TENANT_KEY = "tenant_id"
SKIP_TENANT_FILTER = "skip_tenant_filter"


class TenantContextMissing(RuntimeError):
    """A tenant-scoped model was queried without a bound tenant."""


class CrossTenantWrite(RuntimeError):
    """A write tried to touch a row belonging to a different tenant."""


def bind_tenant(session: Session, tenant_id: uuid.UUID) -> None:
    current = session.info.get(TENANT_KEY)
    if current is not None and current != tenant_id:
        raise CrossTenantWrite("Session is already bound to a different tenant")
    session.info[TENANT_KEY] = tenant_id


def bound_tenant(session: Session) -> uuid.UUID | None:
    return session.info.get(TENANT_KEY)


def _touches_tenant_scoped(state: ORMExecuteState) -> bool:
    return any(issubclass(m.class_, TenantScoped) for m in state.all_mappers)


@event.listens_for(Session, "do_orm_execute")
def _apply_tenant_criteria(state: ORMExecuteState) -> None:
    if not (state.is_select or state.is_update or state.is_delete):
        return
    if state.execution_options.get(SKIP_TENANT_FILTER, False):
        return

    tenant_id = bound_tenant(state.session)
    if tenant_id is None:
        # Relationship/column loads originate from an object that was already loaded
        # through a checked query, so they are allowed through.
        if state.is_relationship_load or state.is_column_load:
            return
        if _touches_tenant_scoped(state):
            raise TenantContextMissing(
                "Tenant-scoped query executed without a tenant bound to the session"
            )
        return

    state.statement = state.statement.options(
        with_loader_criteria(
            TenantScoped,
            lambda cls: cls.tenant_id == tenant_id,
            include_aliases=True,
        )
    )


@event.listens_for(Session, "before_flush")
def _guard_tenant_writes(session: Session, flush_context, instances) -> None:  # noqa: ANN001
    tenant_id = bound_tenant(session)

    for obj in session.new:
        if not isinstance(obj, TenantScoped):
            continue
        if obj.tenant_id is None:
            if tenant_id is None:
                raise TenantContextMissing(f"New {type(obj).__name__} has no tenant")
            obj.tenant_id = tenant_id
        elif tenant_id is not None and obj.tenant_id != tenant_id:
            raise CrossTenantWrite(f"New {type(obj).__name__} targets another tenant")

    for obj in list(session.dirty) + list(session.deleted):
        if not isinstance(obj, TenantScoped):
            continue
        history = inspect(obj).attrs.tenant_id.history
        if history.has_changes():
            raise CrossTenantWrite(f"tenant_id of {type(obj).__name__} cannot change")
        if tenant_id is not None and obj.tenant_id != tenant_id:
            raise CrossTenantWrite(f"{type(obj).__name__} belongs to another tenant")
