from tests.conftest import register

API = "/api/v1"


def test_department_crud_and_audit_trail(client):
    owner = register(client, "Acme", "owner@acme.com")

    created = client.post(
        f"{API}/departments",
        headers=owner,
        json={"name": "  Jurídico  ", "description": "Contratos"},
    )
    assert created.status_code == 201
    dept = created.json()
    assert dept["name"] == "Jurídico"

    updated = client.patch(
        f"{API}/departments/{dept['id']}", headers=owner, json={"is_active": False}
    )
    assert updated.json()["is_active"] is False
    active = client.get(f"{API}/departments?include_inactive=false", headers=owner).json()
    assert dept["id"] not in {d["id"] for d in active}

    assert client.delete(f"{API}/departments/{dept['id']}", headers=owner).status_code == 204
    assert client.get(f"{API}/departments/{dept['id']}", headers=owner).status_code == 404

    actions = [e["action"] for e in client.get(f"{API}/audit-logs", headers=owner).json()]
    for expected in ("department.created", "department.updated", "department.deleted"):
        assert expected in actions


def test_duplicate_department_name_conflicts(client):
    owner = register(client, "Acme", "owner@acme.com")
    resp = client.post(f"{API}/departments", headers=owner, json={"name": "Financeiro"})
    assert resp.status_code == 409

    other = client.post(f"{API}/departments", headers=owner, json={"name": "Jurídico"}).json()
    rename = client.patch(
        f"{API}/departments/{other['id']}", headers=owner, json={"name": "Suporte"}
    )
    assert rename.status_code == 409


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
