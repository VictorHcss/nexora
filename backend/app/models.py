"""Imports every model so SQLAlchemy metadata (and Alembic autogenerate) sees them all."""

from app.core.db import Base
from app.modules.audit.models import AuditLog
from app.modules.departments.models import Department
from app.modules.tenants.models import Tenant
from app.modules.users.models import Membership, User

__all__ = ["AuditLog", "Base", "Department", "Membership", "Tenant", "User"]
