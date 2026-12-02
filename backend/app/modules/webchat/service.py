import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import TenantContext
from app.core.errors import NotFound, TooManyRequests, Unauthorized
from app.core.ratelimit import RateLimiter
from app.core.security import InvalidToken, create_visitor_token, decode_visitor_token
from app.core.session import get_db
from app.core.tenancy import SKIP_TENANT_FILTER, bind_tenant
from app.modules.audit import service as audit
from app.modules.conversations import service as conversations
from app.modules.conversations.models import (
    Channel,
    ChannelIdentity,
    Conversation,
    Direction,
    Message,
)
from app.modules.webchat.models import WebChatWidget
from app.modules.webchat.schemas import SessionCreate, SessionOut, WidgetCreate, WidgetUpdate

_settings = get_settings()
session_limiter_ip = RateLimiter(_settings.webchat_sessions_per_hour_per_ip, 3600)
session_limiter_widget = RateLimiter(_settings.webchat_sessions_per_hour_per_widget, 3600)


# --- Admin -------------------------------------------------------------------------------


def list_widgets(ctx: TenantContext) -> list[WebChatWidget]:
    return list(ctx.db.scalars(select(WebChatWidget).order_by(WebChatWidget.created_at)))


def get_widget(ctx: TenantContext, widget_id: uuid.UUID) -> WebChatWidget:
    widget = ctx.db.scalar(select(WebChatWidget).where(WebChatWidget.id == widget_id))
    if widget is None:
        raise NotFound("Widget not found")
    return widget


def create_widget(ctx: TenantContext, body: WidgetCreate) -> WebChatWidget:
    widget = WebChatWidget(**body.model_dump())
    ctx.db.add(widget)
    ctx.db.flush()
    audit.record(
        ctx.db,
        action="webchat.widget_created",
        entity_type="webchat_widget",
        entity_id=widget.id,
        actor_user_id=ctx.user.id,
        details={"name": widget.name, "allowed_origins": widget.allowed_origins},
    )
    ctx.db.commit()
    return widget


def update_widget(ctx: TenantContext, widget_id: uuid.UUID, body: WidgetUpdate) -> WebChatWidget:
    widget = get_widget(ctx, widget_id)
    for field, value in body.model_dump().items():
        setattr(widget, field, value)
    audit.record(
        ctx.db,
        action="webchat.widget_updated",
        entity_type="webchat_widget",
        entity_id=widget.id,
        actor_user_id=ctx.user.id,
        details={"allowed_origins": widget.allowed_origins, "is_active": widget.is_active},
    )
    ctx.db.commit()
    return widget


def delete_widget(ctx: TenantContext, widget_id: uuid.UUID) -> None:
    widget = get_widget(ctx, widget_id)
    ctx.db.delete(widget)
    audit.record(
        ctx.db,
        action="webchat.widget_deleted",
        entity_type="webchat_widget",
        entity_id=widget.id,
        actor_user_id=ctx.user.id,
    )
    ctx.db.commit()


# --- Public / visitor --------------------------------------------------------------------


def public_widget(db: Session, public_key: str) -> WebChatWidget:
    """Resolves the tenant from the widget's public key (the only tenant input of WebChat)."""
    widget = db.scalar(
        select(WebChatWidget)
        .where(WebChatWidget.public_key == public_key, WebChatWidget.is_active)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    )
    if widget is None:
        raise NotFound("Chat not available")
    return widget


def client_ip(request: Request) -> str:
    # Set by the Next.js proxy. Spoofable by direct callers, which is why there is also a
    # per-widget ceiling and a per-visitor message limit.
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "?")


def start_session(db: Session, public_key: str, body: SessionCreate, ip: str) -> SessionOut:
    widget = public_widget(db, public_key)
    for limiter, key in (
        (session_limiter_ip, f"{public_key}:{ip}"),
        (session_limiter_widget, public_key),
    ):
        wait = limiter.hit(key)
        if wait is not None:
            raise TooManyRequests(
                "Too many chat sessions, try again later", details={"retry_after": int(wait) + 1}
            )

    bind_tenant(db, widget.tenant_id)
    identity = conversations.get_or_create_identity(
        db,
        channel=Channel.WEBCHAT,
        external_id="v_" + secrets.token_urlsafe(16),
        display_name=body.name or None,
    )
    db.commit()
    token = create_visitor_token(
        identity_id=identity.id, tenant_id=widget.tenant_id, widget_id=widget.id
    )
    return SessionOut(token=token, name=identity.display_name)


@dataclass(frozen=True, slots=True)
class VisitorContext:
    db: Session
    widget: WebChatWidget
    identity: ChannelIdentity


def get_visitor(
    x_visitor_token: str | None = Header(None), db: Session = Depends(get_db)
) -> VisitorContext:
    if not x_visitor_token:
        raise Unauthorized("Missing visitor token")
    try:
        identity_id, tenant_id, widget_id = decode_visitor_token(x_visitor_token)
    except InvalidToken as exc:
        raise Unauthorized("Invalid or expired chat session") from exc

    widget = db.scalar(
        select(WebChatWidget)
        .where(WebChatWidget.id == widget_id)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    )
    # Disabling or deleting a widget ends its sessions immediately.
    if widget is None or not widget.is_active or widget.tenant_id != tenant_id:
        raise Unauthorized("Chat not available")
    bind_tenant(db, tenant_id)
    identity = db.scalar(
        select(ChannelIdentity).where(
            ChannelIdentity.id == identity_id, ChannelIdentity.channel == Channel.WEBCHAT
        )
    )
    if identity is None:
        raise Unauthorized("Invalid chat session")
    return VisitorContext(db=db, widget=widget, identity=identity)


def visitor_messages(v: VisitorContext) -> list[Message]:
    ids = list(
        v.db.scalars(select(Conversation.id).where(Conversation.identity_id == v.identity.id))
    )
    return conversations.list_messages(v.db, ids) if ids else []


def visitor_send(v: VisitorContext, body: str) -> Message:
    # Counted in the database so the limit holds across API instances.
    since = datetime.now(UTC) - timedelta(minutes=1)
    recent = v.db.scalar(
        select(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Conversation.identity_id == v.identity.id,
            Message.direction == Direction.INBOUND,
            Message.occurred_at >= since,
        )
    )
    if recent >= get_settings().webchat_messages_per_minute:
        raise TooManyRequests("You are sending messages too fast. Wait a moment.")

    message = conversations.ingest_inbound(
        v.db,
        conversations.InboundEvent(
            channel=Channel.WEBCHAT,
            external_id=v.identity.external_id,
            body=body,
            occurred_at=datetime.now(UTC),
        ),
    )
    v.db.commit()
    if message is None:  # cannot happen: webchat messages have no provider id to deduplicate
        raise RuntimeError("WebChat message was not stored")
    return message
