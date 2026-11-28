"""Multi-tenant isolation: no company may read or change another company's data."""

import uuid

import pytest
from sqlalchemy import select

from app.core.tenancy import CrossTenantWrite, TenantContextMissing, bind_tenant
from app.modules.departments.models import Department
from app.modules.tenants.models import Tenant
from app.modules.users.models import Membership

API = "/api/v1"


def _first_department(client, headers):
    return client.get(f"{API}/departments", headers=headers).json()[0]


def test_listings_only_show_own_tenant_data(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    client.post(f"{API}/departments", headers=acme, json={"name": "Jurídico Acme"})

    globex_names = {d["name"] for d in client.get(f"{API}/departments", headers=globex).json()}
    assert "Jurídico Acme" not in globex_names
    assert len(globex_names) == 4

    globex_users = client.get(f"{API}/users", headers=globex).json()
    assert [u["email"] for u in globex_users] == ["owner@globex.com"]

    globex_audit = client.get(f"{API}/audit-logs", headers=globex).json()
    assert all(e["action"] != "department.created" for e in globex_audit)


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_cannot_access_other_tenant_department_by_id(client, two_tenants, method):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    acme_dept = _first_department(client, acme)

    kwargs = {"json": {"name": "Hacked"}} if method == "patch" else {}
    resp = getattr(client, method)(f"{API}/departments/{acme_dept['id']}", headers=globex, **kwargs)
    assert resp.status_code == 404  # indistinguishable from a non-existent id

    still_there = client.get(f"{API}/departments/{acme_dept['id']}", headers=acme)
    assert still_there.status_code == 200
    assert still_there.json()["name"] == acme_dept["name"]


def test_cannot_manage_other_tenant_user(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    agent = client.post(
        f"{API}/users",
        headers=acme,
        json={"email": "agent@acme.com", "full_name": "Agent", "password": "agent-pass"},
    ).json()

    assert client.get(f"{API}/users/{agent['membership_id']}", headers=globex).status_code == 404
    resp = client.patch(
        f"{API}/users/{agent['membership_id']}", headers=globex, json={"is_active": False}
    )
    assert resp.status_code == 404
    assert client.get(f"{API}/users/{agent['membership_id']}", headers=acme).json()["is_active"]


def test_client_supplied_tenant_id_is_ignored(client, two_tenants):
    acme, globex = two_tenants["acme"], two_tenants["globex"]
    acme_tenant_id = client.get(f"{API}/tenant", headers=acme).json()["id"]

    resp = client.post(
        f"{API}/departments",
        headers=globex,
        json={"name": "Infiltrado", "tenant_id": acme_tenant_id},
    )
    assert resp.status_code == 201
    acme_names = {d["name"] for d in client.get(f"{API}/departments", headers=acme).json()}
    assert "Infiltrado" not in acme_names


def test_same_department_name_allowed_across_tenants(client, two_tenants):
    for headers in two_tenants.values():
        resp = client.post(f"{API}/departments", headers=headers, json={"name": "Ouvidoria"})
        assert resp.status_code == 201


# --- ORM guard: protects even code paths that forget to filter ---------------------------


def _tenant_ids(db):
    return {t.slug: t.id for t in db.scalars(select(Tenant))}


def test_guard_scopes_queries_to_bound_tenant(client, two_tenants, db):
    ids = _tenant_ids(db)
    bind_tenant(db, ids["acme-ltda"])
    depts = db.scalars(select(Department)).all()
    assert depts and {d.tenant_id for d in depts} == {ids["acme-ltda"]}
    memberships = db.scalars(select(Membership)).all()
    assert {m.tenant_id for m in memberships} == {ids["acme-ltda"]}


def test_guard_fails_closed_without_tenant(client, two_tenants, db):
    with pytest.raises(TenantContextMissing):
        db.scalars(select(Department)).all()


def test_guard_rejects_writes_into_another_tenant(client, two_tenants, db):
    ids = _tenant_ids(db)
    bind_tenant(db, ids["acme-ltda"])
    db.add(Department(name="Sneaky", tenant_id=ids["globex-sa"]))
    with pytest.raises(CrossTenantWrite):
        db.flush()


def test_guard_rejects_moving_row_between_tenants(client, two_tenants, db):
    ids = _tenant_ids(db)
    bind_tenant(db, ids["acme-ltda"])
    dept = db.scalars(select(Department)).first()
    dept.tenant_id = ids["globex-sa"]
    with pytest.raises(CrossTenantWrite):
        db.flush()


def test_session_cannot_be_rebound_to_another_tenant(client, two_tenants, db):
    ids = _tenant_ids(db)
    bind_tenant(db, ids["acme-ltda"])
    with pytest.raises(CrossTenantWrite):
        bind_tenant(db, uuid.uuid4())
