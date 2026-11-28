from tests.conftest import login, register

API = "/api/v1"


def _create(client, headers, email, role="agent"):
    return client.post(
        f"{API}/users",
        headers=headers,
        json={"email": email, "full_name": "Some Person", "password": "member-pass", "role": role},
    )


def test_owner_creates_admin_and_agent(client):
    owner = register(client, "Acme", "owner@acme.com")
    assert _create(client, owner, "admin@acme.com", "admin").status_code == 201
    assert _create(client, owner, "agent@acme.com", "agent").status_code == 201
    emails = [u["email"] for u in client.get(f"{API}/users", headers=owner).json()]
    assert set(emails) == {"owner@acme.com", "admin@acme.com", "agent@acme.com"}


def test_nobody_can_create_an_owner(client):
    owner = register(client, "Acme", "owner@acme.com")
    assert _create(client, owner, "x@acme.com", "owner").status_code == 403


def test_admin_can_only_manage_agents(client):
    owner = register(client, "Acme", "owner@acme.com")
    _create(client, owner, "admin@acme.com", "admin")
    other_admin = _create(client, owner, "admin2@acme.com", "admin").json()
    admin = login(client, "admin@acme.com", "member-pass")

    assert _create(client, admin, "agent@acme.com", "agent").status_code == 201
    assert _create(client, admin, "admin3@acme.com", "admin").status_code == 403
    resp = client.patch(
        f"{API}/users/{other_admin['membership_id']}", headers=admin, json={"is_active": False}
    )
    assert resp.status_code == 403


def test_agent_has_read_only_access(client):
    owner = register(client, "Acme", "owner@acme.com")
    _create(client, owner, "agent@acme.com", "agent")
    agent = login(client, "agent@acme.com", "member-pass")

    assert client.get(f"{API}/departments", headers=agent).status_code == 200
    assert client.get(f"{API}/users", headers=agent).status_code == 200
    assert client.post(f"{API}/departments", headers=agent, json={"name": "X1"}).status_code == 403
    assert _create(client, agent, "y@acme.com").status_code == 403
    assert client.get(f"{API}/audit-logs", headers=agent).status_code == 403
    assert client.patch(f"{API}/tenant", headers=agent, json={"name": "Nope"}).status_code == 403


def test_cannot_change_own_membership(client):
    owner = register(client, "Acme", "owner@acme.com")
    me = client.get(f"{API}/users", headers=owner).json()[0]
    resp = client.patch(
        f"{API}/users/{me['membership_id']}", headers=owner, json={"is_active": False}
    )
    assert resp.status_code == 403


def test_duplicate_member_email_conflicts(client):
    owner = register(client, "Acme", "owner@acme.com")
    assert _create(client, owner, "agent@acme.com").status_code == 201
    assert _create(client, owner, "AGENT@acme.com").status_code == 409
