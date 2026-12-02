"""Conversation services shared by every channel.

Channels feed `ingest_inbound` with already-normalized events and receive replies through a
`ChannelAdapter`. Nothing here knows about WhatsApp payloads or WebChat sessions.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.context import TenantContext
from app.core.errors import BadGateway, Conflict, NotFound
from app.modules.audit import service as audit
from app.modules.conversations.models import (
    Channel,
    ChannelIdentity,
    Conversation,
    ConversationMode,
    ConversationStatus,
    Customer,
    Direction,
    Message,
    MessageStatus,
    SenderType,
)
from app.modules.users.models import Membership

PREVIEW_LEN = 200


# --- Channel adapters --------------------------------------------------------------------


class DeliveryError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ChannelAdapter(Protocol):
    def deliver(self, db: Session, conversation: Conversation, message: Message) -> str | None:
        """Sends an outbound message. Returns the channel's message id, if it has one."""
        ...


def get_adapter(channel: Channel) -> ChannelAdapter:
    # Imported here to keep channels depending on conversations, never the reverse.
    from app.modules.webchat.adapter import WebChatAdapter
    from app.modules.whatsapp.adapter import WhatsAppAdapter

    return {Channel.WHATSAPP: WhatsAppAdapter(), Channel.WEBCHAT: WebChatAdapter()}[channel]


# --- Inbound -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class InboundEvent:
    channel: Channel
    external_id: str
    body: str | None
    occurred_at: datetime
    display_name: str | None = None
    phone: str | None = None
    message_type: str = "text"
    provider_message_id: str | None = None


def get_or_create_identity(
    db: Session,
    *,
    channel: Channel,
    external_id: str,
    display_name: str | None = None,
    phone: str | None = None,
) -> ChannelIdentity:
    """Find the person behind a channel id, creating customer + identity on first contact."""
    stmt = select(ChannelIdentity).where(
        ChannelIdentity.channel == channel, ChannelIdentity.external_id == external_id
    )
    identity = db.scalar(stmt)
    if identity is None:
        try:
            with db.begin_nested():
                customer = Customer(name=display_name, phone=phone)
                identity = ChannelIdentity(
                    customer=customer,
                    channel=channel,
                    external_id=external_id,
                    display_name=display_name,
                )
                db.add(identity)
        except IntegrityError:  # created concurrently by another delivery
            identity = db.scalar(stmt)
            if identity is None:
                raise
    if display_name and identity.display_name != display_name:
        identity.display_name = display_name
        if not identity.customer.name:
            identity.customer.name = display_name
    return identity


def open_conversation(db: Session, identity: ChannelIdentity, at: datetime) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.identity_id == identity.id,
            Conversation.status == ConversationStatus.OPEN,
        )
    )
    if conversation is None:
        conversation = Conversation(
            identity=identity,
            channel=identity.channel,
            status=ConversationStatus.OPEN,
            mode=ConversationMode.BOT,
            last_message_at=at,
        )
        db.add(conversation)
        db.flush()
    return conversation


def _touch(conversation: Conversation, message: Message) -> None:
    if message.occurred_at >= conversation.last_message_at:
        conversation.last_message_at = message.occurred_at
        conversation.last_message_preview = (message.body or f"[{message.message_type}]")[
            :PREVIEW_LEN
        ]


def ingest_inbound(db: Session, event: InboundEvent) -> Message | None:
    """Stores a customer message. Returns None if this channel message was already stored.

    The session must already be bound to the tenant the channel resolved.
    """
    if event.provider_message_id and db.scalar(
        select(Message.id).where(Message.provider_message_id == event.provider_message_id)
    ):
        return None

    identity = get_or_create_identity(
        db,
        channel=event.channel,
        external_id=event.external_id,
        display_name=event.display_name,
        phone=event.phone,
    )
    conversation = open_conversation(db, identity, event.occurred_at)
    message = Message(
        conversation_id=conversation.id,
        direction=Direction.INBOUND,
        sender_type=SenderType.CUSTOMER,
        provider_message_id=event.provider_message_id,
        message_type=event.message_type,
        body=event.body,
        status=MessageStatus.RECEIVED,
        occurred_at=event.occurred_at,
    )
    db.add(message)
    _touch(conversation, message)
    db.flush()
    return message


# --- Agent side --------------------------------------------------------------------------


def list_conversations(
    ctx: TenantContext,
    *,
    status: ConversationStatus | None,
    channel: Channel | None,
    mine: bool,
    limit: int,
) -> list[Conversation]:
    stmt = select(Conversation).order_by(Conversation.last_message_at.desc()).limit(limit)
    if status:
        stmt = stmt.where(Conversation.status == status)
    if channel:
        stmt = stmt.where(Conversation.channel == channel)
    if mine:
        stmt = stmt.where(Conversation.assigned_membership_id == ctx.membership.id)
    return list(ctx.db.scalars(stmt))


def get_conversation(ctx: TenantContext, conversation_id: uuid.UUID) -> Conversation:
    conversation = ctx.db.scalar(select(Conversation).where(Conversation.id == conversation_id))
    if conversation is None:
        raise NotFound("Conversation not found")
    return conversation


def list_messages(
    db: Session, conversation_ids: list[uuid.UUID], limit: int = 200
) -> list[Message]:
    stmt = (
        select(Message)
        .where(Message.conversation_id.in_(conversation_ids))
        .order_by(Message.occurred_at.desc(), Message.created_at.desc())
        .limit(limit)
    )
    return list(reversed(db.scalars(stmt).all()))


def _active_member(ctx: TenantContext, membership_id: uuid.UUID) -> Membership:
    member = ctx.db.scalar(
        select(Membership).where(Membership.id == membership_id, Membership.is_active)
    )
    if member is None:
        raise NotFound("Agent not found")
    return member


def send_outbound(
    db: Session,
    conversation: Conversation,
    *,
    body: str,
    sender_type: SenderType,
    sent_by_user_id: uuid.UUID | None,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        direction=Direction.OUTBOUND,
        sender_type=sender_type,
        sent_by_user_id=sent_by_user_id,
        message_type="text",
        body=body,
        status=MessageStatus.ACCEPTED,
        occurred_at=datetime.now(UTC),
    )
    db.add(message)
    db.flush()
    try:
        provider_id = get_adapter(conversation.channel).deliver(db, conversation, message)
    except DeliveryError as exc:
        # Keep failed attempts in the history so the agent sees what did not go out.
        message.status = MessageStatus.FAILED
        message.error = exc.message
        db.commit()
        raise BadGateway(exc.message, details={"message_id": str(message.id)}) from exc
    if provider_id:
        message.provider_message_id = provider_id
    else:
        message.status = MessageStatus.SENT
    _touch(conversation, message)
    return message


def reply(ctx: TenantContext, conversation_id: uuid.UUID, body: str) -> Message:
    conversation = get_conversation(ctx, conversation_id)
    if conversation.status != ConversationStatus.OPEN:
        raise Conflict("Conversation is closed")
    # An agent answering takes the conversation over: automation must stop replying.
    conversation.mode = ConversationMode.HUMAN
    if conversation.assigned_membership_id is None:
        conversation.assigned_membership_id = ctx.membership.id
    message = send_outbound(
        ctx.db, conversation, body=body, sender_type=SenderType.AGENT, sent_by_user_id=ctx.user.id
    )
    ctx.db.commit()
    return message


def start_whatsapp_conversation(ctx: TenantContext, to: str, body: str) -> Conversation:
    """Agent-initiated contact by phone number (WhatsApp's 24h window rules still apply)."""
    identity = get_or_create_identity(ctx.db, channel=Channel.WHATSAPP, external_id=to, phone=to)
    conversation = open_conversation(ctx.db, identity, datetime.now(UTC))
    ctx.db.commit()
    reply(ctx, conversation.id, body)
    return conversation


def assign(
    ctx: TenantContext, conversation_id: uuid.UUID, membership_id: uuid.UUID | None
) -> Conversation:
    """Take over (own id), transfer (another agent) or hand back to automation (None)."""
    conversation = get_conversation(ctx, conversation_id)
    if conversation.status != ConversationStatus.OPEN:
        raise Conflict("Conversation is closed")
    previous = conversation.assigned_membership_id
    if membership_id is None:
        conversation.assigned_membership_id = None
        conversation.mode = ConversationMode.BOT
    else:
        conversation.assigned_membership_id = _active_member(ctx, membership_id).id
        conversation.mode = ConversationMode.HUMAN
    audit.record(
        ctx.db,
        action="conversation.assigned",
        entity_type="conversation",
        entity_id=conversation.id,
        actor_user_id=ctx.user.id,
        details={
            "from": str(previous) if previous else None,
            "to": str(membership_id) if membership_id else None,
        },
    )
    ctx.db.commit()
    return conversation


def close(ctx: TenantContext, conversation_id: uuid.UUID) -> Conversation:
    conversation = get_conversation(ctx, conversation_id)
    if conversation.status == ConversationStatus.CLOSED:
        return conversation
    conversation.status = ConversationStatus.CLOSED
    conversation.closed_at = datetime.now(UTC)
    audit.record(
        ctx.db,
        action="conversation.closed",
        entity_type="conversation",
        entity_id=conversation.id,
        actor_user_id=ctx.user.id,
    )
    ctx.db.commit()
    return conversation
