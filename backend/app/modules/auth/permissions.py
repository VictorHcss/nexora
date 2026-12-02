"""Role-based access control.

Roles are fixed for the MVP and mapped to permissions in code (see ADR 0003).
The backend is the only authority: the frontend just reads the resolved list.
"""

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    AGENT = "agent"


class Permission(StrEnum):
    TENANT_READ = "tenant:read"
    TENANT_MANAGE = "tenant:manage"
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    DEPARTMENTS_READ = "departments:read"
    DEPARTMENTS_MANAGE = "departments:manage"
    AUDIT_READ = "audit:read"
    CHANNELS_MANAGE = "channels:manage"
    MESSAGES_READ = "messages:read"
    MESSAGES_SEND = "messages:send"


_AGENT = {
    Permission.TENANT_READ,
    Permission.USERS_READ,
    Permission.DEPARTMENTS_READ,
    Permission.MESSAGES_READ,
    Permission.MESSAGES_SEND,
}
_ADMIN = _AGENT | {
    Permission.USERS_MANAGE,
    Permission.DEPARTMENTS_MANAGE,
    Permission.AUDIT_READ,
    Permission.CHANNELS_MANAGE,
}
_OWNER = _ADMIN | {Permission.TENANT_MANAGE}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.AGENT: frozenset(_AGENT),
    Role.ADMIN: frozenset(_ADMIN),
    Role.OWNER: frozenset(_OWNER),
}

# Which roles a given role may grant or revoke. Nobody can create another owner via the API.
ASSIGNABLE_ROLES: dict[Role, frozenset[Role]] = {
    Role.OWNER: frozenset({Role.ADMIN, Role.AGENT}),
    Role.ADMIN: frozenset({Role.AGENT}),
    Role.AGENT: frozenset(),
}


def permissions_for(role: Role) -> frozenset[Permission]:
    return ROLE_PERMISSIONS[role]
