from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.database import get_db
from app.main import app


def test_database_connection_failure_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable():
        raise OperationalError(
            "private SQL", {}, Exception("private connection secret")
        )

    monkeypatch.setitem(app.dependency_overrides, get_db, unavailable)
    with TestClient(app) as client:
        response = client.get("/api/brands")
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "detail": "Database is temporarily unavailable. Please try again later."
    }


client = TestClient(app)


def test_health_reports_connected_database() -> None:
    with patch("app.api.routes.database_is_available", return_value=True):
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_reports_unavailable_database() -> None:
    with patch("app.api.routes.database_is_available", return_value=False):
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
