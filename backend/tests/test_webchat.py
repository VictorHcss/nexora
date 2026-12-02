"""WebChat: widget admin, anonymous visitor sessions, abuse limits, isolation."""

import pytest

from app.core.security import create_access_token, decode_access_token
from tests.conftest import login, register

API = "/api/v1"


@pytest.fixture
def owner(client):
    return register(client, "Acme", "owner@acme.com")


def _widget(client, headers, **overrides):
    body = {
        "name": "Site",
        "allowed_origins": ["https://www.Acme.com.br/contato"],
        "greeting": "Olá! Como podemos ajudar?",
        **overrides,
    }
    resp = client.post(f"{API}/webchat/widgets", headers=headers, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _session(client, key, name=None, ip="203.0.113.7"):
    return client.post(
        f"{API}/webchat/public/{key}/sessions", json={"name": name}, headers={"x-forwarded-for": ip}
    )


def _visitor(client, key, name=None):
    resp = _session(client, key, name)
    assert resp.status_code == 201, resp.text
    return {"x-visitor-token": resp.json()["token"]}


def test_widget_admin_and_public_config(client, owner):
    w = _widget(client, owner)
    assert w["public_key"].startswith("wc_")
    assert w["allowed_origins"] == ["https://www.acme.com.br"]  # normalized to an origin
    cfg = client.get(f"{API}/webchat/public/{w['public_key']}/config").json()
    assert cfg == {
        "name": "Site",
        "greeting": "Olá! Como podemos ajudar?",
        "accent_color": "#3b54d9",
        "allowed_origins": ["https://www.acme.com.br"],
    }
    assert client.get(f"{API}/webchat/public/wc_nope/config").status_code == 404


def test_invalid_origin_is_rejected(client, owner):
    resp = client.post(
        f"{API}/webchat/widgets",
        headers=owner,
        json={"name": "Site", "allowed_origins": ["javascript:alert(1)"]},
    )
    assert resp.status_code == 422


def test_agents_cannot_manage_widgets(client, owner):
    client.post(
        f"{API}/users",
        headers=owner,
        json={"email": "agent@acme.com", "full_name": "Agent", "password": "agent-pass"},
    )
    agent = login(client, "agent@acme.com", "agent-pass")
    assert (
        client.post(f"{API}/webchat/widgets", headers=agent, json={"name": "X1"}).status_code == 403
    )


def test_visitor_conversation_round_trip(client, owner):
    key = _widget(client, owner)["public_key"]
    visitor = _visitor(client, key, name="Carla")

    sent = client.post(
        f"{API}/webchat/visitor/messages",
        headers=visitor,
        json={"body": "Quero a segunda via do boleto"},
    )
    assert sent.status_code == 201

    [conv] = client.get(f"{API}/conversations", headers=owner).json()
    assert conv["channel"] == "webchat" and conv["contact"] == "Carla"
    reply = client.post(
        f"{API}/conversations/{conv['id']}/messages",
        headers=owner,
        json={"body": "Claro! Já te envio."},
    )
    assert reply.status_code == 201 and reply.json()["status"] == "sent"

    seen = client.get(f"{API}/webchat/visitor/messages", headers=visitor).json()
    assert [(m["sender_type"], m["body"]) for m in seen] == [
        ("customer", "Quero a segunda via do boleto"),
        ("agent", "Claro! Já te envio."),
    ]
    assert "sent_by_user_id" not in seen[1] and "error" not in seen[1]


def test_visitors_only_see_their_own_conversation(client, owner):
    key = _widget(client, owner)["public_key"]
    a, b = _visitor(client, key, "A"), _visitor(client, key, "B")
    client.post(f"{API}/webchat/visitor/messages", headers=a, json={"body": "mensagem de A"})
    assert client.get(f"{API}/webchat/visitor/messages", headers=b).json() == []


def test_visitor_token_is_not_a_staff_token_and_vice_versa(client, owner):
    key = _widget(client, owner)["public_key"]
    visitor = _visitor(client, key)
    staff_header = {"Authorization": f"Bearer {visitor['x-visitor-token']}"}
    assert client.get(f"{API}/conversations", headers=staff_header).status_code == 401

    staff_token = owner["Authorization"].split()[1]
    user_id, tenant_id = decode_access_token(staff_token)
    resp = client.get(f"{API}/webchat/visitor/messages", headers={"x-visitor-token": staff_token})
    assert resp.status_code == 401
    forged = create_access_token(user_id=user_id, tenant_id=tenant_id)[0]
    assert (
        client.get(
            f"{API}/webchat/visitor/messages", headers={"x-visitor-token": forged}
        ).status_code
        == 401
    )


def test_disabling_widget_ends_sessions(client, owner):
    w = _widget(client, owner)
    visitor = _visitor(client, w["public_key"])
    client.put(
        f"{API}/webchat/widgets/{w['id']}", headers=owner, json={"name": "Site", "is_active": False}
    )
    assert client.get(f"{API}/webchat/visitor/messages", headers=visitor).status_code == 401
    assert _session(client, w["public_key"]).status_code == 404


def test_visitor_message_rate_limit(client, owner):
    key = _widget(client, owner)["public_key"]
    visitor = _visitor(client, key)
    codes = [
        client.post(
            f"{API}/webchat/visitor/messages", headers=visitor, json={"body": f"spam {i}"}
        ).status_code
        for i in range(11)
    ]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_session_rate_limit_per_ip(client, owner):
    key = _widget(client, owner)["public_key"]
    codes = [_session(client, key).status_code for _ in range(21)]
    assert codes[:20] == [201] * 20 and codes[20] == 429
    assert _session(client, key, ip="198.51.100.9").status_code == 201  # another visitor


def test_widget_of_one_tenant_never_leaks_into_another(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    acme_w = _widget(client, acme)
    visitor = _visitor(client, acme_w["public_key"])
    client.post(f"{API}/webchat/visitor/messages", headers=visitor, json={"body": "oi acme"})

    assert client.get(f"{API}/conversations", headers=globex).json() == []
    assert client.get(f"{API}/webchat/widgets", headers=globex).json() == []
    resp = client.put(
        f"{API}/webchat/widgets/{acme_w['id']}",
        headers=globex,
        json={"name": "Hijack", "allowed_origins": ["https://evil.example"]},
    )
    assert resp.status_code == 404


def test_visitor_input_validation(client, owner):
    key = _widget(client, owner)["public_key"]
    visitor = _visitor(client, key)
    for body in ("", "   ", "x" * 2001):
        resp = client.post(f"{API}/webchat/visitor/messages", headers=visitor, json={"body": body})
        assert resp.status_code == 422
