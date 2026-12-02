import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://nexora:nexora@localhost:5434/nexora_test"
)
# Must be set before the app (and its settings/engine) is imported.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256-signing"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["ENCRYPTION_KEY"] = "q2sN8m2c6V0Bq9h0p8rW3m5sQx1yZk4tLb7dEa9cF0g="

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _ensure_database(url: str) -> None:
    parsed = make_url(url)
    admin_dsn = parsed.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )
    with psycopg.connect(admin_dsn, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (parsed.database,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{parsed.database}"')


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    """Build the test schema through the real migrations, so they are tested too."""
    _ensure_database(TEST_DATABASE_URL)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def _clean_tables() -> Iterator[None]:
    from app.modules.webchat import service as webchat

    webchat.session_limiter_ip.reset()
    webchat.session_limiter_widget.reset()
    yield
    from app.core.session import engine
    from app.models import Base

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    from app.core.session import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def register(client: TestClient, company: str, email: str, password: str = "s3cret-pass"):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "company_name": company,
            "full_name": f"Owner {company}",
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def login(client: TestClient, email: str, password: str = "s3cret-pass", **extra):
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password, **extra})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def two_tenants(client: TestClient):
    """Two independent companies, each with an owner. Returns their auth headers."""
    return {
        "acme": register(client, "Acme Ltda", "owner@acme.com"),
        "globex": register(client, "Globex SA", "owner@globex.com"),
    }
