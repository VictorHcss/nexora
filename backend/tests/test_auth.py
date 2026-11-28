from datetime import UTC, datetime, timedelta

import jwt

from tests.conftest import login, register

API = "/api/v1"


def test_register_creates_company_owner_and_default_departments(client):
    headers = register(client, "Padaria São João", "Dono@Padaria.com")

    me = client.get(f"{API}/auth/me", headers=headers).json()
    assert me["user"]["email"] == "dono@padaria.com"  # normalized
    assert me["tenant"]["slug"] == "padaria-sao-joao"
    assert me["role"] == "owner"
    assert "tenant:manage" in me["permissions"]

    names = [d["name"] for d in client.get(f"{API}/departments", headers=headers).json()]
    assert names == ["Administrativo", "Comercial", "Financeiro", "Suporte"]


def test_register_rejects_duplicate_email_and_slug(client):
    register(client, "Acme", "a@acme.com")
    dup_email = client.post(
        f"{API}/auth/register",
        json={
            "company_name": "Other",
            "full_name": "X Y",
            "email": "A@acme.com",
            "password": "12345678",
        },
    )
    assert dup_email.status_code == 409
    dup_slug = client.post(
        f"{API}/auth/register",
        json={
            "company_name": "Acme",
            "full_name": "X Y",
            "email": "b@acme.com",
            "password": "12345678",
        },
    )
    assert dup_slug.status_code == 409


def test_register_validates_input(client):
    resp = client.post(
        f"{API}/auth/register",
        json={
            "company_name": "Acme",
            "full_name": "X Y",
            "email": "not-an-email",
            "password": "short",
        },
    )
    assert resp.status_code == 422


def test_login_success_and_wrong_password(client):
    register(client, "Acme", "a@acme.com")
    headers = login(client, "A@ACME.com")
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200

    bad = client.post(f"{API}/auth/login", json={"email": "a@acme.com", "password": "nope-nope"})
    assert bad.status_code == 401
    unknown = client.post(f"{API}/auth/login", json={"email": "x@x.com", "password": "nope-nope"})
    assert unknown.status_code == 401
    assert bad.json() == unknown.json()  # no user enumeration


def test_protected_routes_require_valid_token(client):
    assert client.get(f"{API}/auth/me").status_code == 401
    garbage = {"Authorization": "Bearer not-a-jwt"}
    assert client.get(f"{API}/auth/me", headers=garbage).status_code == 401


def test_expired_and_forged_tokens_are_rejected(client):
    headers = register(client, "Acme", "a@acme.com")
    token = headers["Authorization"].split()[1]
    claims = jwt.decode(token, options={"verify_signature": False})

    expired = dict(claims, exp=datetime.now(UTC) - timedelta(minutes=1))
    expired_token = jwt.encode(expired, "test-secret-that-is-long-enough-for-hs256-signing")
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert resp.status_code == 401

    forged_token = jwt.encode(claims, "attacker-secret-attacker-secret-attacker")
    resp = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {forged_token}"})
    assert resp.status_code == 401


def test_deactivated_member_loses_access_immediately(client):
    owner = register(client, "Acme", "a@acme.com")
    created = client.post(
        f"{API}/users",
        headers=owner,
        json={
            "email": "agent@acme.com",
            "full_name": "Agent One",
            "password": "agent-pass",
            "role": "agent",
        },
    )
    agent = login(client, "agent@acme.com", "agent-pass")
    assert client.get(f"{API}/auth/me", headers=agent).status_code == 200

    client.patch(
        f"{API}/users/{created.json()['membership_id']}", headers=owner, json={"is_active": False}
    )
    assert client.get(f"{API}/auth/me", headers=agent).status_code == 401
    relogin = client.post(
        f"{API}/auth/login", json={"email": "agent@acme.com", "password": "agent-pass"}
    )
    assert relogin.status_code == 401
