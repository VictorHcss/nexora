import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints, field_validator

from app.modules.conversations.models import (
    Channel,
    Conversation,
    ConversationMode,
    ConversationStatus,
    Direction,
    MessageStatus,
    SenderType,
)

MessageBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)
]


def phone_digits(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if not 10 <= len(digits) <= 15:
        raise ValueError("must be a phone number with country and area code, e.g. 5511999999999")
    return digits


class CustomerOut(BaseModel):
    id: uuid.UUID
    name: str | None
    phone: str | None


class ConversationOut(BaseModel):
    id: uuid.UUID
    channel: Channel
    status: ConversationStatus
    mode: ConversationMode
    assigned_membership_id: uuid.UUID | None
    customer: CustomerOut
    contact: str  # what identifies the customer on this channel (number or visitor name)
    last_message_at: datetime
    last_message_preview: str | None
    created_at: datetime
    closed_at: datetime | None

    @classmethod
    def of(cls, c: Conversation) -> "ConversationOut":
        identity, customer = c.identity, c.identity.customer
        if c.channel == Channel.WHATSAPP:
            contact = identity.external_id
        else:
            contact = identity.display_name or "Visitante do site"
        return cls(
            id=c.id,
            channel=c.channel,
            status=c.status,
            mode=c.mode,
            assigned_membership_id=c.assigned_membership_id,
            customer=CustomerOut(id=customer.id, name=customer.name, phone=customer.phone),
            contact=contact,
            last_message_at=c.last_message_at,
            last_message_preview=c.last_message_preview,
            created_at=c.created_at,
            closed_at=c.closed_at,
        )


class MessageOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    conversation_id: uuid.UUID
    direction: Direction
    sender_type: SenderType
    sent_by_user_id: uuid.UUID | None
    message_type: str
    body: str | None
    status: MessageStatus
    error: str | None
    occurred_at: datetime


class ReplyIn(BaseModel):
    body: MessageBody


class AssignIn(BaseModel):
    membership_id: uuid.UUID | None


class StartWhatsApp(BaseModel):
    to: str
    body: MessageBody

    @field_validator("to")
    @classmethod
    def _to(cls, v: str) -> str:
        return phone_digits(v)
