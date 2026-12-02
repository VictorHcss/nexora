"""Channel-agnostic conversation rules: identities, open/closed lifecycle, takeover, isolation."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.core.tenancy import bind_tenant
from app.modules.conversations import service
from app.modules.conversations.models import Channel, Conversation
from app.modules.tenants.models import Tenant
from tests.conftest import login, register

API = "/api/v1"


def _ingest(db, tenant_slug, external_id, body, provider_id=None, name=None):
    tenant = db.scalar(select(Tenant).where(Tenant.slug == tenant_slug))
    db.info.pop("tenant_id", None)
    bind_tenant(db, tenant.id)
    msg = service.ingest_inbound(
        db,
        service.InboundEvent(
            channel=Channel.WHATSAPP,
            external_id=external_id,
            body=body,
            display_name=name,
            phone=external_id,
            provider_message_id=provider_id,
            occurred_at=datetime.now(UTC),
        ),
    )
    db.commit()
    return msg


@pytest.fixture
def owner(client):
    return register(client, "Acme", "owner@acme.com")


def _convs(client, headers, **params):
    return client.get(f"{API}/conversations", headers=headers, params=params).json()


def test_first_contact_creates_customer_identity_and_conversation(client, owner, db):
    _ingest(db, "acme", "5511999999999", "Oi", name="Maria")
    _ingest(db, "acme", "5511999999999", "Tudo bem?")
    [conv] = _convs(client, owner)
    assert conv["customer"]["name"] == "Maria" and conv["mode"] == "bot"
    msgs = client.get(f"{API}/conversations/{conv['id']}/messages", headers=owner).json()
    assert [m["body"] for m in msgs] == ["Oi", "Tudo bem?"]


def test_same_provider_message_is_ingested_once(client, owner, db):
    assert _ingest(db, "acme", "5511999999999", "Oi", provider_id="wamid.1") is not None
    assert _ingest(db, "acme", "5511999999999", "Oi", provider_id="wamid.1") is None


def test_message_after_close_opens_new_conversation_same_customer(client, owner, db):
    _ingest(db, "acme", "5511999999999", "Primeira")
    [first] = _convs(client, owner)
    assert (
        client.post(f"{API}/conversations/{first['id']}/close", headers=owner).json()["status"]
        == "closed"
    )
    _ingest(db, "acme", "5511999999999", "Voltei")
    convs = _convs(client, owner)
    assert len(convs) == 2 and convs[0]["status"] == "open"
    assert convs[0]["customer"]["id"] == first["customer"]["id"]
    assert [c["id"] for c in _convs(client, owner, status="closed")] == [first["id"]]


def test_cannot_reply_to_closed_conversation(client, owner, db):
    _ingest(db, "acme", "5511999999999", "Oi")
    [conv] = _convs(client, owner)
    client.post(f"{API}/conversations/{conv['id']}/close", headers=owner)
    resp = client.post(
        f"{API}/conversations/{conv['id']}/messages", headers=owner, json={"body": "Olá"}
    )
    assert resp.status_code == 409


def test_take_over_transfer_and_hand_back(client, owner, db):
    client.post(
        f"{API}/users",
        headers=owner,
        json={"email": "agent@acme.com", "full_name": "Agent", "password": "agent-pass"},
    )
    agent = login(client, "agent@acme.com", "agent-pass")
    agent_mid = next(
        u["membership_id"]
        for u in client.get(f"{API}/users", headers=owner).json()
        if u["email"] == "agent@acme.com"
    )
    owner_mid = next(
        u["membership_id"]
        for u in client.get(f"{API}/users", headers=owner).json()
        if u["email"] == "owner@acme.com"
    )
    _ingest(db, "acme", "5511999999999", "Oi")
    [conv] = _convs(client, owner)
    url = f"{API}/conversations/{conv['id']}/assign"

    took = client.post(url, headers=owner, json={"membership_id": owner_mid}).json()
    assert took["mode"] == "human" and took["assigned_membership_id"] == owner_mid
    moved = client.post(url, headers=owner, json={"membership_id": agent_mid}).json()
    assert moved["assigned_membership_id"] == agent_mid
    assert [c["id"] for c in _convs(client, agent, mine=True)] == [conv["id"]]
    back = client.post(url, headers=agent, json={"membership_id": None}).json()
    assert back["mode"] == "bot" and back["assigned_membership_id"] is None


def test_agent_reply_takes_over_conversation(client, owner, db):
    _ingest(db, "acme", "5511999999999", "Oi")
    [conv] = _convs(client, owner)
    # WhatsApp is not connected: the reply fails, but the takeover still happens.
    client.post(f"{API}/conversations/{conv['id']}/messages", headers=owner, json={"body": "Olá"})
    after = client.get(f"{API}/conversations/{conv['id']}", headers=owner).json()
    assert after["mode"] == "human" and after["assigned_membership_id"] is not None


def test_conversations_are_isolated_between_tenants(client, two_tenants, db):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    _ingest(db, "acme-ltda", "5511999999999", "segredo da acme")
    [conv] = _convs(client, acme)
    assert _convs(client, globex) == []
    for method, path, body in (
        ("get", f"/conversations/{conv['id']}", None),
        ("get", f"/conversations/{conv['id']}/messages", None),
        ("post", f"/conversations/{conv['id']}/messages", {"body": "x"}),
        ("post", f"/conversations/{conv['id']}/close", None),
        ("post", f"/conversations/{conv['id']}/assign", {"membership_id": None}),
    ):
        resp = getattr(client, method)(
            f"{API}{path}", headers=globex, **({"json": body} if body is not None else {})
        )
        assert resp.status_code == 404, path


def test_cannot_assign_member_of_another_tenant(client, two_tenants, db):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    globex_mid = client.get(f"{API}/users", headers=globex).json()[0]["membership_id"]
    _ingest(db, "acme-ltda", "5511999999999", "Oi")
    [conv] = _convs(client, acme)
    resp = client.post(
        f"{API}/conversations/{conv['id']}/assign", headers=acme, json={"membership_id": globex_mid}
    )
    assert resp.status_code == 404


def test_same_number_is_a_different_customer_per_tenant(client, two_tenants, db):
    _ingest(db, "acme-ltda", "5511999999999", "Oi Acme")
    _ingest(db, "globex-sa", "5511999999999", "Oi Globex")
    a = _convs(client, two_tenants["acme"])[0]
    g = _convs(client, two_tenants["globex"])[0]
    assert a["customer"]["id"] != g["customer"]["id"]
    assert db.scalars(select(Conversation).execution_options(skip_tenant_filter=True)).all()
