import csv
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.security import COOKIE_NAME, hash_token
from app.db.database import get_db
from app.db.models import Base, LoginSession, UserCredential
from app.main import app
from scripts.import_data import import_dataset
from scripts.seed_demo_credentials import DEMO_PASSWORDS, seed_demo_credentials

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "dataset"


@pytest.fixture(scope="module")
def database() -> Iterator[object]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: object, _: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        import_dataset(db, DATA_DIR)
        seed_demo_credentials(db)
        seed_demo_credentials(db)

    def override_db() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    yield engine
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(database: object) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, user_id: str) -> dict[str, object]:
    with (DATA_DIR / "users.csv").open(encoding="utf-8", newline="") as source:
        email = next(
            row["email"] for row in csv.DictReader(source) if row["user_id"] == user_id
        )
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": DEMO_PASSWORDS[user_id]},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    return response.json()


def test_five_users_get_only_their_assigned_brands(client: TestClient) -> None:
    expected = {
        "U01": {"B01"},
        "U02": {"B01", "B02", "B03"},
        "U03": {"B05", "B06"},
        "U04": {"B05", "B06", "B07"},
        "U05": {"B02"},
    }
    for user_id, permitted in expected.items():
        account = login(client, user_id)
        assert account["user"]["user_id"] == user_id
        response = client.get("/api/brands")
        assert response.status_code == 200
        assert {brand["brand_id"] for brand in response.json()} == permitted
        assert client.get("/api/auth/me").json()["user"]["user_id"] == user_id


def test_passwords_are_argon2id_hashes(database: object) -> None:
    with Session(database) as db:
        credentials = db.scalars(select(UserCredential)).all()
    assert len(credentials) == 5
    for credential in credentials:
        assert credential.password_hash.startswith("$argon2id$")
        assert credential.password_hash != DEMO_PASSWORDS[credential.user_id]


def test_invalid_password_and_missing_authentication(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": "anna.lindqvist@ncg.example.se", "password": "wrong"},
    )
    assert response.status_code == 401
    assert COOKIE_NAME not in response.cookies
    for path in ("/api/auth/me", "/api/brands", "/api/brands/B01"):
        assert client.get(path).status_code == 401


def test_cross_brand_access_is_rejected_even_with_query_tampering(
    client: TestClient,
) -> None:
    login(client, "U01")
    assert client.get("/api/brands/B01").status_code == 200
    assert client.get("/api/brands/B05").status_code == 404
    response = client.get("/api/brands/B05?user_id=U03&allowed_brands=B05")
    assert response.status_code == 404
    response = client.get("/api/brands?user_id=U03&allowed_brands=B05")
    assert {brand["brand_id"] for brand in response.json()} == {"B01"}


def test_logout_requires_csrf_and_invalidates_session(client: TestClient) -> None:
    account = login(client, "U02")
    original_cookie = client.cookies.get(COOKIE_NAME)
    assert original_cookie is not None
    assert client.post("/api/auth/logout").status_code == 403
    assert client.get("/api/auth/me").status_code == 200
    assert (
        client.post(
            "/api/auth/logout",
            headers={
                "Origin": "https://attacker.example",
                "X-CSRF-Token": account["csrf_token"],
            },
        ).status_code
        == 403
    )
    response = client.post(
        "/api/auth/logout",
        headers={"X-CSRF-Token": account["csrf_token"]},
    )
    assert response.status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    # Clearing the browser cookie alone must not leave a reusable server session.
    client.cookies.set(COOKIE_NAME, original_cookie, path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_session_cookie_is_http_only_and_expires(
    client: TestClient, database: object
) -> None:
    login(client, "U05")
    cookie = client.cookies.get(COOKIE_NAME)
    assert cookie is not None
    with Session(database) as db:
        session = db.get(LoginSession, hash_token(cookie))
        assert session is not None
        assert session.token_hash != cookie
        session.expires_at_unix = int(time.time()) - 1
        db.commit()
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/brands").status_code == 401


def test_cookie_flags_and_login_origin(client: TestClient) -> None:
    blocked = client.post(
        "/api/auth/login",
        json={
            "email": "anna.lindqvist@ncg.example.se",
            "password": DEMO_PASSWORDS["U01"],
        },
        headers={"Origin": "https://attacker.example"},
    )
    assert blocked.status_code == 403
    response = client.post(
        "/api/auth/login",
        json={
            "email": "anna.lindqvist@ncg.example.se",
            "password": DEMO_PASSWORDS["U01"],
        },
    )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=28800" in cookie
    assert "path=/api" in cookie
