import pytest
from fastapi.testclient import TestClient

from hermes_cinema import db
from hermes_cinema.admin import app as admin
from hermes_cinema.db.films import upsert_film

AUTH = ("admin", "secret")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(admin.settings, "admin_user", "admin")
    monkeypatch.setattr(admin.settings, "admin_password", "secret")
    monkeypatch.setattr(admin.settings, "db_path", tmp_path / "test.db")
    return TestClient(admin.app)


def test_health_is_public(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_auth_required(client):
    assert client.get("/").status_code == 401
    assert client.get("/", auth=("admin", "wrong")).status_code == 401


def test_auth_disabled_without_password(client, monkeypatch):
    monkeypatch.setattr(admin.settings, "admin_password", "")
    assert client.get("/", auth=AUTH).status_code == 503


def test_dashboard(client):
    conn = db.connect(admin.settings.db_path)
    upsert_film(conn, "Alien", 1979)
    conn.commit()
    with db.track_run(conn, "tmdb") as run:
        run["items"] = 5
    conn.close()

    response = client.get("/", auth=AUTH)
    assert response.status_code == 200
    assert "Tableau de bord" in response.text
    assert "tmdb" in response.text
