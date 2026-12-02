import secrets
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantScoped, Timestamps, UUIDPrimaryKey, str_enum


class Provider(StrEnum):
    META = "meta"
    DATAFY = "datafy"


class WhatsAppIntegration(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    """A WhatsApp number connected to a tenant. One per tenant in the MVP.

    `phone_number_id` is globally unique: it is how an incoming webhook (which carries no
    tenant information) is mapped to its tenant.
    """

    __tablename__ = "whatsapp_integrations"
    __table_args__ = (UniqueConstraint("tenant_id"),)

    provider: Mapped[Provider] = mapped_column(str_enum(Provider), nullable=False)
    phone_number_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_phone_number: Mapped[str | None] = mapped_column(String(32))
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_hint: Mapped[str] = mapped_column(String(40), nullable=False)
    # Meta: the app secret. Datafy: the per-number `whsec_` secret. Used to verify webhooks.
    webhook_secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    # Meta webhooks are configured per app, with a URL and a verify token chosen by us:
    # the URL carries this random key so each integration has its own endpoint.
    webhook_key: Mapped[str] = mapped_column(
        String(43), nullable=False, unique=True, default=lambda: secrets.token_urlsafe(24)
    )
    verify_token: Mapped[str] = mapped_column(
        String(64), nullable=False, default=lambda: secrets.token_urlsafe(24)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class WebhookEventStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    IGNORED = "ignored"
    FAILED = "failed"


class WebhookEvent(UUIDPrimaryKey, TenantScoped, Base):
    """One item (message or status) of a verified webhook delivery.

    `(provider, external_id)` is unique, so a provider retry of the same delivery is
    recorded once and processed once (idempotency).
    """

    __tablename__ = "webhook_events"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)

    provider: Mapped[Provider] = mapped_column(str_enum(Provider), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[WebhookEventStatus] = mapped_column(
        str_enum(WebhookEventStatus), default=WebhookEventStatus.PENDING, nullable=False, index=True
    )
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
