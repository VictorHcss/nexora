"""WhatsApp via Datafy: configuration, sending, signed idempotent webhooks, tenant isolation."""

import json
import time
from datetime import datetime

import httpx
import pytest
from sqlalchemy import select

from app.core.crypto import decrypt
from app.modules.whatsapp import service
from app.modules.whatsapp.models import WebhookEvent, WhatsAppIntegration
from app.modules.whatsapp.providers import (
    DatafyProvider,
    InvalidSignature,
    MetaCloudProvider,
    ProviderError,
    datafy_signature,
    meta_signature,
    verify_datafy_signature,
)
from tests.conftest import login, register

API = "/api/v1"
SECRET = "whsec_acme_secret_123"
TOKEN = "sk_live_acme_token_abcdef"


def _connect(client, headers, pid="111111", secret=SECRET, token=TOKEN, provider="datafy"):
    resp = client.put(
        f"{API}/whatsapp/integration",
        headers=headers,
        json={
            "provider": provider,
            "phone_number_id": pid,
            "display_phone_number": "+55 11 98888-7777",
            "access_token": token,
            "webhook_secret": secret,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _inbound(pid="111111", wamid="wamid.IN1", sender="5511999999999", text="Bom dia!"):
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "5511988887777",
                                "phone_number_id": pid,
                            },
                            "contacts": [{"profile": {"name": "Maria Souza"}, "wa_id": sender}],
                            "messages": [
                                {
                                    "from": sender,
                                    "id": wamid,
                                    "timestamp": str(int(time.time())),
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def _status(wamid, status, pid="111111", errors=None):
    st = {
        "id": wamid,
        "status": status,
        "timestamp": str(int(time.time())),
        "recipient_id": "5511999999999",
    }
    if errors:
        st["errors"] = errors
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "1",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": pid},
                            "statuses": [st],
                        },
                    }
                ],
            }
        ],
    }


def _post_webhook(client, payload, secret=SECRET, ts=None, tamper=False):
    raw = json.dumps(payload).encode()
    ts = str(ts if ts is not None else int(time.time()))
    sig = datafy_signature(secret, ts, raw)
    if tamper:
        raw = raw.replace(b"Bom dia", b"Hacked!")
    return client.post(
        f"{API}/webhooks/datafy",
        content=raw,
        headers={
            "content-type": "application/json",
            "x-datafy-signature-256": sig,
            "x-datafy-timestamp": ts,
        },
    )


def _all_messages(client, headers):
    """Every message of every conversation of the tenant, oldest first."""
    convs = client.get(f"{API}/conversations", headers=headers).json()
    msgs = [
        m
        for c in convs
        for m in client.get(f"{API}/conversations/{c['id']}/messages", headers=headers).json()
    ]
    return sorted(msgs, key=lambda m: datetime.fromisoformat(m["occurred_at"]))


def _send(client, headers, to, body):
    return client.post(
        f"{API}/conversations/whatsapp", headers=headers, json={"to": to, "body": body}
    )


class FakeProvider:
    def __init__(self, fail: str | None = None):
        self.sent: list[tuple[str, str]] = []
        self.fail = fail

    def send_text(self, *, to, body):
        if self.fail:
            raise ProviderError(self.fail, status_code=400)
        self.sent.append((to, body))
        from app.modules.whatsapp.providers import SentMessage

        return SentMessage(provider_message_id=f"wamid.OUT{len(self.sent)}")


@pytest.fixture
def fake_provider(monkeypatch):
    fake = FakeProvider()
    monkeypatch.setattr(service, "provider_factory", lambda integration: fake)
    return fake


# --- Integration settings ----------------------------------------------------------------


def test_connect_stores_secrets_encrypted_and_never_returns_them(client, db):
    owner = register(client, "Acme", "owner@acme.com")
    body = _connect(client, owner)
    assert body["access_token_hint"] == "sk_live_…cdef"
    assert body["webhook_path"] == "/api/v1/webhooks/datafy"
    assert TOKEN not in json.dumps(body) and SECRET not in json.dumps(body)

    row = db.scalars(select(WhatsAppIntegration).execution_options(skip_tenant_filter=True)).one()
    assert row.access_token_encrypted != TOKEN and decrypt(row.access_token_encrypted) == TOKEN
    assert decrypt(row.webhook_secret_encrypted) == SECRET

    audit = client.get(f"{API}/audit-logs", headers=owner).json()
    assert audit[0]["action"] == "whatsapp.connected"
    assert TOKEN not in json.dumps(audit) and SECRET not in json.dumps(audit)


def test_update_keeps_secrets_when_omitted(client, db):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    resp = client.put(
        f"{API}/whatsapp/integration",
        headers=owner,
        json={"provider": "datafy", "phone_number_id": "111111", "is_active": False},
    )
    assert resp.status_code == 200 and resp.json()["is_active"] is False
    row = db.scalars(select(WhatsAppIntegration).execution_options(skip_tenant_filter=True)).one()
    assert decrypt(row.access_token_encrypted) == TOKEN


def test_first_setup_requires_secrets(client):
    owner = register(client, "Acme", "owner@acme.com")
    resp = client.put(
        f"{API}/whatsapp/integration",
        headers=owner,
        json={"provider": "datafy", "phone_number_id": "111111"},
    )
    assert resp.status_code == 400


def test_number_cannot_be_connected_by_two_tenants(client, two_tenants):
    _connect(client, two_tenants["acme"])
    resp = client.put(
        f"{API}/whatsapp/integration",
        headers=two_tenants["globex"],
        json={
            "phone_number_id": "111111",
            "access_token": "sk_live_other_1",
            "webhook_secret": "whsec_other",
        },
    )
    assert resp.status_code == 409


def test_agents_cannot_manage_integration_but_can_message(client, fake_provider):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    client.post(
        f"{API}/users",
        headers=owner,
        json={"email": "agent@acme.com", "full_name": "Agent", "password": "agent-pass"},
    )
    agent = login(client, "agent@acme.com", "agent-pass")
    assert client.get(f"{API}/whatsapp/integration", headers=agent).status_code == 403
    resp = _send(client, agent, "+55 (11) 99999-9999", "Olá")
    assert resp.status_code == 201
    assert fake_provider.sent == [("5511999999999", "Olá")]


# --- Sending -----------------------------------------------------------------------------


def test_send_requires_connected_number(client, fake_provider):
    owner = register(client, "Acme", "owner@acme.com")
    resp = _send(client, owner, "5511999999999", "Olá")
    assert resp.status_code == 502
    assert "No active WhatsApp number" in resp.json()["error"]["message"]
    assert fake_provider.sent == []
    [msg] = _all_messages(client, owner)
    assert msg["status"] == "failed"


def test_failed_send_is_recorded_and_reported(client, monkeypatch):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    monkeypatch.setattr(
        service,
        "provider_factory",
        lambda i: FakeProvider(fail="WhatsApp error 131047: janela de 24h"),
    )
    resp = _send(client, owner, "5511999999999", "Olá")
    assert resp.status_code == 502
    assert "131047" in resp.json()["error"]["message"]
    [msg] = _all_messages(client, owner)
    assert msg["status"] == "failed" and "131047" in msg["error"]


def test_datafy_provider_request_and_error_mapping():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        if seen["body"]["to"] == "5500000000000":
            return httpx.Response(429, json={"statusCode": 429, "message": "Rate limit excedido"})
        return httpx.Response(
            200, json={"messaging_product": "whatsapp", "messages": [{"id": "wamid.X"}]}
        )

    def provider():
        return DatafyProvider(
            access_token="sk_live_t",
            phone_number_id="123",
            base_url="https://cloud.test",
            transport=httpx.MockTransport(handler),
        )

    assert provider().send_text(to="5511999999999", body="Oi").provider_message_id == "wamid.X"
    assert seen["url"] == "https://cloud.test/v1/123/messages"
    assert seen["auth"] == "Bearer sk_live_t"
    assert seen["body"]["type"] == "text" and seen["body"]["text"]["body"] == "Oi"

    with pytest.raises(ProviderError, match="Rate limit"):
        provider().send_text(to="5500000000000", body="Oi")


# --- Signature ---------------------------------------------------------------------------


def test_signature_verification():
    raw, ts = b'{"a":1}', "1700000000"
    sig = datafy_signature("whsec_x", ts, raw)
    verify_datafy_signature(
        secret="whsec_x",
        signature=sig,
        timestamp=ts,
        raw_body=raw,
        max_age_seconds=300,
        now=1700000100,
    )
    for kwargs in (
        {"signature": sig.replace("a", "b", 1)},
        {"raw_body": b'{"a":2}'},
        {"now": 1700000301},  # replay outside the window
        {"signature": None},
        {"timestamp": "abc"},
    ):
        args = {
            "secret": "whsec_x",
            "signature": sig,
            "timestamp": ts,
            "raw_body": raw,
            "max_age_seconds": 300,
            "now": 1700000100,
            **kwargs,
        }
        with pytest.raises(InvalidSignature):
            verify_datafy_signature(**args)


# --- Webhook -----------------------------------------------------------------------------


def test_inbound_message_is_stored(client):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    resp = _post_webhook(client, _inbound())
    assert resp.status_code == 200 and resp.json()["new_events"] == 1

    [msg] = _all_messages(client, owner)
    assert msg["direction"] == "inbound" and msg["body"] == "Bom dia!"
    assert msg["sender_type"] == "customer"
    [conv] = client.get(f"{API}/conversations", headers=owner).json()
    assert conv["channel"] == "whatsapp" and conv["contact"] == "5511999999999"
    assert (
        conv["customer"]["name"] == "Maria Souza" and conv["customer"]["phone"] == "5511999999999"
    )
    assert conv["last_message_preview"] == "Bom dia!" and conv["status"] == "open"


def test_duplicate_delivery_is_processed_once(client, db):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    assert _post_webhook(client, _inbound()).json()["new_events"] == 1
    assert _post_webhook(client, _inbound()).json()["new_events"] == 0  # provider retry
    assert len(_all_messages(client, owner)) == 1
    events = db.scalars(select(WebhookEvent).execution_options(skip_tenant_filter=True)).all()
    assert len(events) == 1 and events[0].status == "processed"


@pytest.mark.parametrize(
    "kwargs", [{"secret": "whsec_wrong"}, {"tamper": True}, {"ts": int(time.time()) - 3600}]
)
def test_unverified_webhooks_are_rejected(client, kwargs):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    resp = _post_webhook(client, _inbound(), **kwargs)
    assert resp.status_code == 401
    assert _all_messages(client, owner) == []


def test_webhook_for_unknown_number_is_ignored(client):
    resp = _post_webhook(client, _inbound(pid="999"))
    assert resp.status_code == 200 and resp.json()["new_events"] == 0


def test_inactive_integration_does_not_receive(client):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    client.put(
        f"{API}/whatsapp/integration",
        headers=owner,
        json={"provider": "datafy", "phone_number_id": "111111", "is_active": False},
    )
    assert _post_webhook(client, _inbound()).json()["new_events"] == 0


def test_status_updates_advance_but_never_regress(client, fake_provider):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    _send(client, owner, "5511999999999", "Seu pedido saiu")

    def current():
        return _all_messages(client, owner)[0]["status"]

    assert current() == "accepted"
    _post_webhook(client, _status("wamid.OUT1", "delivered"))
    assert current() == "delivered"
    _post_webhook(client, _status("wamid.OUT1", "sent"))  # arrived late
    assert current() == "delivered"
    _post_webhook(client, _status("wamid.OUT1", "read"))
    assert current() == "read"


def test_failed_status_records_error(client, fake_provider):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)
    _send(client, owner, "5511999999999", "Oi")
    _post_webhook(
        client,
        _status(
            "wamid.OUT1",
            "failed",
            errors=[
                {
                    "code": 131047,
                    "title": "Re-engagement message",
                    "error_data": {"details": "More than 24 hours"},
                }
            ],
        ),
    )
    msg = _all_messages(client, owner)[0]
    assert msg["status"] == "failed" and "131047" in msg["error"]


# --- Isolation ---------------------------------------------------------------------------


def test_webhook_routes_to_the_right_tenant_only(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    _connect(client, acme, pid="111111", secret="whsec_acme")
    _connect(client, globex, pid="222222", secret="whsec_globex", token="sk_live_globex_1")

    _post_webhook(
        client, _inbound(pid="111111", wamid="wamid.A", text="para acme"), secret="whsec_acme"
    )
    _post_webhook(
        client, _inbound(pid="222222", wamid="wamid.G", text="para globex"), secret="whsec_globex"
    )

    acme_msgs = [m["body"] for m in _all_messages(client, acme)]
    globex_msgs = [m["body"] for m in _all_messages(client, globex)]
    assert acme_msgs == ["para acme"] and globex_msgs == ["para globex"]
    assert len(client.get(f"{API}/conversations", headers=globex).json()) == 1


def test_tenant_secret_cannot_sign_for_another_tenant_number(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    _connect(client, acme, pid="111111", secret="whsec_acme")
    _connect(client, globex, pid="222222", secret="whsec_globex", token="sk_live_globex_1")
    # Globex's secret, pretending to be a message to Acme's number:
    resp = _post_webhook(client, _inbound(pid="111111"), secret="whsec_globex")
    assert resp.status_code == 401
    assert _all_messages(client, acme) == []


# --- Meta Cloud API (direct) -------------------------------------------------------------

APP_SECRET = "meta_app_secret_123"


def _connect_meta(client, headers, pid="333333"):
    return _connect(
        client, headers, pid=pid, secret=APP_SECRET, token="EAAG_meta_token_xyz", provider="meta"
    )


def _post_meta(client, path, payload, secret=APP_SECRET):
    raw = json.dumps(payload).encode()
    return client.post(
        path,
        content=raw,
        headers={
            "content-type": "application/json",
            "x-hub-signature-256": meta_signature(secret, raw),
        },
    )


def test_meta_connection_exposes_per_integration_webhook_and_verify_token(client):
    owner = register(client, "Acme", "owner@acme.com")
    body = _connect_meta(client, owner)
    assert body["provider"] == "meta"
    assert body["webhook_path"].startswith("/api/v1/webhooks/meta/")
    assert len(body["verify_token"]) >= 24
    assert APP_SECRET not in json.dumps(body)


def test_meta_verification_handshake(client):
    owner = register(client, "Acme", "owner@acme.com")
    body = _connect_meta(client, owner)
    path = body["webhook_path"]

    ok = client.get(
        path,
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": body["verify_token"],
            "hub.challenge": "1158201444",
        },
    )
    assert ok.status_code == 200 and ok.text == "1158201444"

    bad = client.get(
        path, params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"}
    )
    assert bad.status_code == 403
    unknown = client.get(
        "/api/v1/webhooks/meta/nope",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": body["verify_token"],
            "hub.challenge": "1",
        },
    )
    assert unknown.status_code == 404


def test_meta_inbound_message_and_status(client, fake_provider):
    owner = register(client, "Acme", "owner@acme.com")
    path = _connect_meta(client, owner)["webhook_path"]

    resp = _post_meta(client, path, _inbound(pid="333333", wamid="wamid.M1", text="Oi Meta"))
    assert resp.status_code == 200 and resp.json()["new_events"] == 1
    assert (
        _post_meta(client, path, _inbound(pid="333333", wamid="wamid.M1")).json()["new_events"] == 0
    )
    [msg] = _all_messages(client, owner)
    assert msg["body"] == "Oi Meta" and msg["direction"] == "inbound"

    _send(client, owner, "5511999999999", "Resposta")
    _post_meta(client, path, _status("wamid.OUT1", "delivered", pid="333333"))
    out = _all_messages(client, owner)[-1]
    assert out["status"] == "delivered"


@pytest.mark.parametrize("secret", ["wrong_secret", None])
def test_meta_rejects_bad_signatures(client, secret):
    owner = register(client, "Acme", "owner@acme.com")
    path = _connect_meta(client, owner)["webhook_path"]
    raw = json.dumps(_inbound(pid="333333")).encode()
    headers = {"content-type": "application/json"}
    if secret:
        headers["x-hub-signature-256"] = meta_signature(secret, raw)
    assert client.post(path, content=raw, headers=headers).status_code == 401
    assert _all_messages(client, owner) == []


def test_meta_webhook_ignores_items_for_other_numbers(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    acme_path = _connect_meta(client, acme, pid="333333")["webhook_path"]
    _connect(client, globex, pid="444444", secret="whsec_globex", token="sk_live_globex_1")
    # Valid signature on Acme's endpoint, but the item is for Globex's number:
    resp = _post_meta(client, acme_path, _inbound(pid="444444", wamid="wamid.X"))
    assert resp.status_code == 200 and resp.json()["new_events"] == 0
    assert _all_messages(client, globex) == []


def test_datafy_endpoint_does_not_accept_meta_integrations(client):
    owner = register(client, "Acme", "owner@acme.com")
    _connect_meta(client, owner)
    # Even signed with the stored secret, Datafy's endpoint only serves Datafy integrations.
    resp = _post_webhook(client, _inbound(pid="333333"), secret=APP_SECRET)
    assert resp.status_code == 200 and resp.json()["new_events"] == 0


def test_switching_provider_requires_new_credentials(client):
    owner = register(client, "Acme", "owner@acme.com")
    _connect(client, owner)  # datafy
    resp = client.put(
        f"{API}/whatsapp/integration",
        headers=owner,
        json={"provider": "meta", "phone_number_id": "111111"},
    )
    assert resp.status_code == 400
    assert _connect_meta(client, owner, pid="111111")["provider"] == "meta"


def test_meta_provider_request():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        if json.loads(request.content)["to"] == "5500000000000":
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": "(#131030) Recipient phone number not in allowed list",
                        "code": 131030,
                    }
                },
            )
        return httpx.Response(200, json={"messages": [{"id": "wamid.META"}]})

    def provider():
        return MetaCloudProvider(
            access_token="EAAG", phone_number_id="999", transport=httpx.MockTransport(handler)
        )

    assert provider().send_text(to="5511999999999", body="Oi").provider_message_id == "wamid.META"
    assert seen["url"] == "https://graph.facebook.com/v23.0/999/messages"
    assert seen["auth"] == "Bearer EAAG"
    with pytest.raises(ProviderError, match="131030"):
        provider().send_text(to="5500000000000", body="Oi")
