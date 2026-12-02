"""WhatsApp provider abstraction.

The rest of the system only talks to `WhatsAppProvider` and the normalized dataclasses below,
so adding a provider means one sender class plus its webhook signature check.

Two providers are supported, both speaking the WhatsApp Cloud API format:
* Meta directly (graph.facebook.com) — free test number, signs webhooks with the app secret;
* Datafy, an official Meta partner that proxies the Cloud API — signs with timestamp + secret.
"""

import hashlib
import hmac
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

# --- Normalized webhook items ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class InboundMessage:
    phone_number_id: str
    provider_message_id: str
    from_wa_id: str
    contact_name: str | None
    message_type: str
    text: str | None
    occurred_at: datetime
    raw: dict[str, Any]

    @property
    def external_id(self) -> str:
        return f"msg:{self.provider_message_id}"


@dataclass(frozen=True, slots=True)
class StatusUpdate:
    phone_number_id: str
    provider_message_id: str
    status: str  # sent | delivered | read | failed
    recipient_wa_id: str | None
    error: str | None
    occurred_at: datetime
    raw: dict[str, Any]

    @property
    def external_id(self) -> str:
        return f"status:{self.provider_message_id}:{self.status}"


WebhookItem = InboundMessage | StatusUpdate


@dataclass(frozen=True, slots=True)
class SentMessage:
    provider_message_id: str


class ProviderError(Exception):
    """The provider rejected a request or could not be reached."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InvalidSignature(Exception):
    pass


class WhatsAppProvider(Protocol):
    def send_text(self, *, to: str, body: str) -> SentMessage: ...


# --- Cloud API payload parsing (shared by every Cloud-API-compatible provider) ----------


def _ts(value: str | int | None) -> datetime:
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return datetime.now(UTC)


def _text_of(msg: dict[str, Any]) -> str | None:
    kind = msg.get("type")
    if kind == "text":
        return (msg.get("text") or {}).get("body")
    if kind == "button":
        return (msg.get("button") or {}).get("text")
    if kind == "interactive":
        inter = msg.get("interactive") or {}
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return reply.get("title")
    media = msg.get(kind) if isinstance(kind, str) else None
    if isinstance(media, dict) and media.get("caption"):
        return media["caption"]
    return None


def _status_error(status: dict[str, Any]) -> str | None:
    errors = status.get("errors") or []
    if not errors:
        return None
    err = errors[0]
    detail = (err.get("error_data") or {}).get("details") or err.get("message") or ""
    return f"{err.get('code')}: {err.get('title', '')} {detail}".strip()


def phone_number_ids(payload: dict[str, Any]) -> set[str]:
    """The business numbers a delivery refers to (used to find the tenant before verifying)."""
    ids = set()
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            pid = ((change.get("value") or {}).get("metadata") or {}).get("phone_number_id")
            if pid:
                ids.add(str(pid))
    return ids


def parse_cloud_api_webhook(payload: dict[str, Any]) -> list[WebhookItem]:
    """Extracts inbound messages and status updates. Other event fields are ignored."""
    items: list[WebhookItem] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            pid = str((value.get("metadata") or {}).get("phone_number_id") or "")
            names = {
                c.get("wa_id"): (c.get("profile") or {}).get("name")
                for c in value.get("contacts") or []
            }
            for msg in value.get("messages") or []:
                if not msg.get("id") or not msg.get("from"):
                    continue
                items.append(
                    InboundMessage(
                        phone_number_id=pid,
                        provider_message_id=msg["id"],
                        from_wa_id=str(msg["from"]),
                        contact_name=names.get(msg["from"]),
                        message_type=str(msg.get("type") or "unknown"),
                        text=_text_of(msg),
                        occurred_at=_ts(msg.get("timestamp")),
                        raw=msg,
                    )
                )
            for status in value.get("statuses") or []:
                if not status.get("id") or not status.get("status"):
                    continue
                items.append(
                    StatusUpdate(
                        phone_number_id=pid,
                        provider_message_id=status["id"],
                        status=str(status["status"]),
                        recipient_wa_id=status.get("recipient_id"),
                        error=_status_error(status),
                        occurred_at=_ts(status.get("timestamp")),
                        raw=status,
                    )
                )
    return items


# --- Datafy ------------------------------------------------------------------------------


def datafy_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def verify_datafy_signature(
    *,
    secret: str,
    signature: str | None,
    timestamp: str | None,
    raw_body: bytes,
    max_age_seconds: int,
    now: float | None = None,
) -> None:
    """HMAC-SHA256 over `{timestamp}.{raw body}`; rejects replays older than `max_age_seconds`."""
    if not signature or not timestamp:
        raise InvalidSignature("Missing signature headers")
    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise InvalidSignature("Malformed timestamp") from exc
    if abs((now if now is not None else time.time()) - ts) > max_age_seconds:
        raise InvalidSignature("Stale timestamp")
    expected = datafy_signature(secret, timestamp, raw_body)
    if not hmac.compare_digest(expected, signature):
        raise InvalidSignature("Signature mismatch")


def meta_signature(app_secret: str, raw_body: bytes) -> str:
    return "sha256=" + hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()


def verify_meta_signature(*, app_secret: str, signature: str | None, raw_body: bytes) -> None:
    """Meta signs the raw body with the app secret (`X-Hub-Signature-256`).

    There is no timestamp, so replays are not rejected here; they are neutralized by the
    idempotency key on each event instead.
    """
    if not signature:
        raise InvalidSignature("Missing signature header")
    if not hmac.compare_digest(meta_signature(app_secret, raw_body), signature):
        raise InvalidSignature("Signature mismatch")


# --- Senders -----------------------------------------------------------------------------


class CloudApiProvider:
    """Sends through any Cloud-API-compatible endpoint (Meta itself, or a BSP proxy)."""

    name = "WhatsApp"

    def __init__(
        self,
        *,
        access_token: str,
        phone_number_id: str,
        base_url: str,
        path_prefix: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._phone_number_id = phone_number_id
        self._path_prefix = path_prefix.rstrip("/")
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=get_settings().whatsapp_http_timeout_seconds,
            transport=transport,
        )

    def send_text(self, *, to: str, body: str) -> SentMessage:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        }
        path = f"{self._path_prefix}/{self._phone_number_id}/messages"
        try:
            resp = self._client.post(path, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} did not respond in time") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Could not reach {self.name}: {exc.__class__.__name__}") from exc
        finally:
            self._client.close()

        data = _json(resp)
        if resp.status_code >= 400:
            raise ProviderError(
                _error_message(self.name, resp.status_code, data), status_code=resp.status_code
            )
        try:
            return SentMessage(provider_message_id=data["messages"][0]["id"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Unexpected response from {self.name}") from exc


class MetaCloudProvider(CloudApiProvider):
    name = "Meta"

    def __init__(self, *, access_token: str, phone_number_id: str, **kwargs: Any) -> None:
        settings = get_settings()
        kwargs.setdefault("base_url", settings.meta_graph_base_url)
        kwargs.setdefault("path_prefix", f"/{settings.meta_graph_version}")
        super().__init__(access_token=access_token, phone_number_id=phone_number_id, **kwargs)


class DatafyProvider(CloudApiProvider):
    name = "Datafy"

    def __init__(self, *, access_token: str, phone_number_id: str, **kwargs: Any) -> None:
        kwargs.setdefault("base_url", get_settings().datafy_base_url)
        kwargs.setdefault("path_prefix", "/v1")
        super().__init__(access_token=access_token, phone_number_id=phone_number_id, **kwargs)


def _json(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _error_message(provider: str, status_code: int, data: dict[str, Any]) -> str:
    # Meta (and BSPs passing it through): {"error": {...}}; Datafy's own: {"statusCode","message"}
    if isinstance(data.get("error"), dict):
        err = data["error"]
        details = (err.get("error_data") or {}).get("details")
        return f"WhatsApp error {err.get('code', status_code)}: {details or err.get('message')}"
    if data.get("message"):
        return f"{provider} error {status_code}: {data['message']}"
    return f"{provider} error {status_code}"
