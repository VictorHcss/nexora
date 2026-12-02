"""Channel-agnostic conversation model (ADR 0005).

customer ──< channel_identity ──< conversation ──< message

A customer is a person; a channel identity is how that person appears on one channel
(a WhatsApp number, a WebChat visitor id). Channels only create identities and messages;
everything downstream (AI, tickets, agents) works on conversations.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TenantScoped, Timestamps, UUIDPrimaryKey, str_enum


class Channel(StrEnum):
    WHATSAPP = "whatsapp"
    WEBCHAT = "webchat"


class Customer(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    __tablename__ = "customers"

    name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(320))


class ChannelIdentity(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    __tablename__ = "channel_identities"
    __table_args__ = (UniqueConstraint("tenant_id", "channel", "external_id"),)

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[Channel] = mapped_column(str_enum(Channel), nullable=False)
    # WhatsApp: the wa_id (phone digits). WebChat: a random visitor id.
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120))

    customer: Mapped[Customer] = relationship(lazy="joined", innerjoin=True)


class ConversationStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class ConversationMode(StrEnum):
    BOT = "bot"  # automation (AI, from Phase 4) may answer
    HUMAN = "human"  # an agent took over: automation must stay silent


class Conversation(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        # At most one open conversation per identity.
        Index(
            "uq_conversations_open_identity",
            "identity_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_conversations_tenant_last_message", "tenant_id", "last_message_at"),
    )

    identity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("channel_identities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel: Mapped[Channel] = mapped_column(str_enum(Channel), nullable=False)
    status: Mapped[ConversationStatus] = mapped_column(
        str_enum(ConversationStatus), nullable=False, default=ConversationStatus.OPEN
    )
    mode: Mapped[ConversationMode] = mapped_column(
        str_enum(ConversationMode), nullable=False, default=ConversationMode.BOT
    )
    assigned_membership_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memberships.id", ondelete="SET NULL"), index=True
    )
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_message_preview: Mapped[str | None] = mapped_column(String(200))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    identity: Mapped[ChannelIdentity] = relationship(lazy="joined", innerjoin=True)


class Direction(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class SenderType(StrEnum):
    CUSTOMER = "customer"
    AGENT = "agent"
    BOT = "bot"


class MessageStatus(StrEnum):
    RECEIVED = "received"  # inbound
    ACCEPTED = "accepted"  # outbound, accepted by the channel (not yet delivered)
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


# Status updates can arrive out of order; never move a message backwards.
STATUS_RANK = {
    MessageStatus.ACCEPTED: 0,
    MessageStatus.SENT: 1,
    MessageStatus.DELIVERED: 2,
    MessageStatus.READ: 3,
    MessageStatus.FAILED: 4,
}


class Message(UUIDPrimaryKey, Timestamps, TenantScoped, Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("provider_message_id"),
        Index("ix_messages_conversation_occurred", "conversation_id", "occurred_at"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[Direction] = mapped_column(str_enum(Direction, 10), nullable=False)
    sender_type: Mapped[SenderType] = mapped_column(str_enum(SenderType, 10), nullable=False)
    sent_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Channel-side id (WhatsApp wamid). Unique, so a redelivered event is stored once.
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    message_type: Mapped[str] = mapped_column(String(30), nullable=False, default="text")
    body: Mapped[str | None] = mapped_column(Text)
    status: Mapped[MessageStatus] = mapped_column(str_enum(MessageStatus), nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
