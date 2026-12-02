import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.context import TenantContext, require
from app.modules.auth.permissions import Permission
from app.modules.conversations import service
from app.modules.conversations.models import Channel, ConversationStatus
from app.modules.conversations.schemas import (
    AssignIn,
    ConversationOut,
    MessageOut,
    ReplyIn,
    StartWhatsApp,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationOut])
def list_conversations(
    status_: ConversationStatus | None = Query(None, alias="status"),
    channel: Channel | None = None,
    mine: bool = False,
    limit: int = Query(50, ge=1, le=200),
    ctx: TenantContext = Depends(require(Permission.MESSAGES_READ)),
):
    rows = service.list_conversations(ctx, status=status_, channel=channel, mine=mine, limit=limit)
    return [ConversationOut.of(c) for c in rows]


@router.post("/whatsapp", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def start_whatsapp(
    body: StartWhatsApp, ctx: TenantContext = Depends(require(Permission.MESSAGES_SEND))
):
    return ConversationOut.of(service.start_whatsapp_conversation(ctx, body.to, body.body))


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.MESSAGES_READ))
):
    return ConversationOut.of(service.get_conversation(ctx, conversation_id))


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(
    conversation_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.MESSAGES_READ))
):
    conversation = service.get_conversation(ctx, conversation_id)
    return service.list_messages(ctx.db, [conversation.id])


@router.post(
    "/{conversation_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED
)
def reply(
    conversation_id: uuid.UUID,
    body: ReplyIn,
    ctx: TenantContext = Depends(require(Permission.MESSAGES_SEND)),
):
    return service.reply(ctx, conversation_id, body.body)


@router.post("/{conversation_id}/assign", response_model=ConversationOut)
def assign(
    conversation_id: uuid.UUID,
    body: AssignIn,
    ctx: TenantContext = Depends(require(Permission.MESSAGES_SEND)),
):
    return ConversationOut.of(service.assign(ctx, conversation_id, body.membership_id))


@router.post("/{conversation_id}/close", response_model=ConversationOut)
def close(
    conversation_id: uuid.UUID, ctx: TenantContext = Depends(require(Permission.MESSAGES_SEND))
):
    return ConversationOut.of(service.close(ctx, conversation_id))
