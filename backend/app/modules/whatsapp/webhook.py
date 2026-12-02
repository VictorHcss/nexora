"""Inbound webhook: verify → record idempotently → acknowledge → process in background.

The tenant is never taken from the request: it is resolved from the business number
(`phone_number_id`) of a *verified* delivery, using the secret stored for that number.
"""

import hmac
import json
import logging
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt
from app.core.session import SessionLocal
from app.core.tenancy import SKIP_TENANT_FILTER, bind_tenant
from app.modules.conversations.models import STATUS_RANK, Channel, Message, MessageStatus
from app.modules.conversations.service import InboundEvent, ingest_inbound
from app.modules.whatsapp.models import (
    Provider,
    WebhookEvent,
    WebhookEventStatus,
    WhatsAppIntegration,
)
from app.modules.whatsapp.providers import (
    InboundMessage,
    InvalidSignature,
    StatusUpdate,
    parse_cloud_api_webhook,
    phone_number_ids,
    verify_datafy_signature,
    verify_meta_signature,
)

log = logging.getLogger("nexora.whatsapp.webhook")


class WebhookRejected(Exception):
    def __init__(self, status_code: int, reason: str) -> None:
        super().__init__(reason)
        self.status_code = status_code
        self.reason = reason


def _load(raw_body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw_body)
    except ValueError as exc:
        raise WebhookRejected(400, "invalid json") from exc
    if not isinstance(payload, dict):
        raise WebhookRejected(400, "invalid payload")
    return payload


def _integration_by_key(db: Session, webhook_key: str) -> WhatsAppIntegration:
    integration = db.scalar(
        select(WhatsAppIntegration)
        .where(
            WhatsAppIntegration.webhook_key == webhook_key,
            WhatsAppIntegration.provider == Provider.META,
            WhatsAppIntegration.is_active,
        )
        .execution_options(**{SKIP_TENANT_FILTER: True})
    )
    if integration is None:
        raise WebhookRejected(404, "unknown webhook")
    return integration


def verify_meta_subscription(
    db: Session, *, webhook_key: str, mode: str | None, token: str | None, challenge: str | None
) -> str:
    """Meta's GET handshake when the callback URL is saved in the app dashboard."""
    integration = _integration_by_key(db, webhook_key)
    if mode != "subscribe" or not token or challenge is None:
        raise WebhookRejected(400, "invalid verification request")
    if not hmac.compare_digest(token, integration.verify_token):
        raise WebhookRejected(403, "verify token mismatch")
    return challenge


def receive_meta(
    db: Session, *, webhook_key: str, raw_body: bytes, signature: str | None
) -> list[uuid.UUID]:
    integration = _integration_by_key(db, webhook_key)
    try:
        verify_meta_signature(
            app_secret=decrypt(integration.webhook_secret_encrypted),
            signature=signature,
            raw_body=raw_body,
        )
    except InvalidSignature as exc:
        raise WebhookRejected(401, str(exc)) from exc
    return _record(db, integration, _load(raw_body))


def receive_datafy(
    db: Session, *, raw_body: bytes, signature: str | None, timestamp: str | None
) -> list[uuid.UUID]:
    """Returns ids of newly recorded events (empty for duplicates or ignored deliveries)."""
    payload = _load(raw_body)
    pids = phone_number_ids(payload)
    if not pids:
        return []  # account-level events (templates, quality...) are not handled yet

    candidates = db.scalars(
        select(WhatsAppIntegration)
        .where(
            WhatsAppIntegration.phone_number_id.in_(pids),
            WhatsAppIntegration.provider == Provider.DATAFY,
            WhatsAppIntegration.is_active,
        )
        .execution_options(**{SKIP_TENANT_FILTER: True})
    ).all()
    if not candidates:
        log.warning("webhook for unknown number", extra={"phone_number_ids": sorted(pids)})
        return []

    integration = _verified_integration(candidates, raw_body, signature, timestamp)
    return _record(db, integration, payload)


def _record(
    db: Session, integration: WhatsAppIntegration, payload: dict[str, Any]
) -> list[uuid.UUID]:
    """Stores each item of a verified delivery once; only items for this integration's number."""
    bind_tenant(db, integration.tenant_id)

    items = [
        i
        for i in parse_cloud_api_webhook(payload)
        if i.phone_number_id == integration.phone_number_id
    ]
    new_ids: list[uuid.UUID] = []
    for item in items:
        event_id = db.scalar(
            pg_insert(WebhookEvent)
            .values(
                id=uuid.uuid4(),
                tenant_id=integration.tenant_id,
                provider=integration.provider,
                external_id=item.external_id,
                event_type="message" if isinstance(item, InboundMessage) else "status",
                payload=_serialize(item),
            )
            .on_conflict_do_nothing(index_elements=["provider", "external_id"])
            .returning(WebhookEvent.id)
        )
        if event_id is not None:
            new_ids.append(event_id)
    db.commit()
    log.info(
        "webhook received",
        extra={"items": len(items), "new": len(new_ids), "tenant_id": str(integration.tenant_id)},
    )
    return new_ids


def _verified_integration(
    candidates: list[WhatsAppIntegration] | Any,
    raw_body: bytes,
    signature: str | None,
    timestamp: str | None,
) -> WhatsAppIntegration:
    max_age = get_settings().webhook_max_age_seconds
    for integration in candidates:
        try:
            verify_datafy_signature(
                secret=decrypt(integration.webhook_secret_encrypted),
                signature=signature,
                timestamp=timestamp,
                raw_body=raw_body,
                max_age_seconds=max_age,
            )
            return integration
        except InvalidSignature as exc:
            reason = str(exc)
    raise WebhookRejected(401, reason)


def _serialize(item: InboundMessage | StatusUpdate) -> dict[str, Any]:
    data = asdict(item)
    data["occurred_at"] = item.occurred_at.isoformat()
    data["kind"] = "message" if isinstance(item, InboundMessage) else "status"
    return data


def _deserialize(payload: dict[str, Any]) -> InboundMessage | StatusUpdate:
    data = dict(payload)
    kind = data.pop("kind")
    data["occurred_at"] = datetime.fromisoformat(data["occurred_at"])
    return InboundMessage(**data) if kind == "message" else StatusUpdate(**data)


# --- Processing --------------------------------------------------------------------------


def process_events(event_ids: list[uuid.UUID]) -> None:
    """Background step. Each event gets its own session/transaction so one failure is isolated."""
    for event_id in event_ids:
        with SessionLocal() as db:
            process_event(db, event_id)


def process_event(db: Session, event_id: uuid.UUID) -> None:
    event = db.scalar(
        select(WebhookEvent)
        .where(WebhookEvent.id == event_id)
        .execution_options(**{SKIP_TENANT_FILTER: True})
    )
    if event is None or event.status == WebhookEventStatus.PROCESSED:
        return
    bind_tenant(db, event.tenant_id)
    event.attempts += 1
    try:
        item = _deserialize(event.payload)
        if isinstance(item, InboundMessage):
            _store_inbound(db, item)
            event.status = WebhookEventStatus.PROCESSED
        else:
            applied = _apply_status(db, item)
            event.status = WebhookEventStatus.PROCESSED if applied else WebhookEventStatus.IGNORED
        event.error = None
        event.processed_at = datetime.now(UTC)
        db.commit()
    except Exception as exc:  # keep the event for inspection/reprocessing
        db.rollback()
        log.exception("webhook event failed", extra={"event_id": str(event_id)})
        db.execute(
            update(WebhookEvent)
            .where(WebhookEvent.id == event_id)
            .values(
                status=WebhookEventStatus.FAILED,
                error=str(exc)[:2000],
                attempts=WebhookEvent.attempts + 1,
            )
        )
        db.commit()


def _store_inbound(db: Session, item: InboundMessage) -> None:
    ingest_inbound(
        db,
        InboundEvent(
            channel=Channel.WHATSAPP,
            external_id=item.from_wa_id,
            display_name=item.contact_name,
            phone=item.from_wa_id,
            body=item.text,
            message_type=item.message_type,
            provider_message_id=item.provider_message_id,
            occurred_at=item.occurred_at,
        ),
    )


def _apply_status(db: Session, item: StatusUpdate) -> bool:
    message = db.scalar(
        select(Message).where(Message.provider_message_id == item.provider_message_id)
    )
    if message is None:
        return False  # sent outside Nexora (e.g. from the phone app)
    try:
        new_status = MessageStatus(item.status)
    except ValueError:
        return False
    if STATUS_RANK.get(new_status, -1) > STATUS_RANK.get(message.status, -1):
        message.status = new_status
        if item.error:
            message.error = item.error
    return True
