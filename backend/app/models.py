"""Imports every model so SQLAlchemy metadata (and Alembic autogenerate) sees them all."""

from app.core.db import Base
from app.modules.audit.models import AuditLog
from app.modules.conversations.models import (
    ChannelIdentity,
    Conversation,
    Customer,
    Message,
)
from app.modules.departments.models import Department
from app.modules.tenants.models import Tenant
from app.modules.users.models import Membership, User
from app.modules.webchat.models import WebChatWidget
from app.modules.whatsapp.models import WebhookEvent, WhatsAppIntegration

__all__ = [
    "AuditLog",
    "Base",
    "ChannelIdentity",
    "Conversation",
    "Customer",
    "Department",
    "Membership",
    "Message",
    "Tenant",
    "User",
    "WebChatWidget",
    "WebhookEvent",
    "WhatsAppIntegration",
]
