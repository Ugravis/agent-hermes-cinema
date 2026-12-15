import pytest
from fastapi.testclient import TestClient

from hermes_cinema import db
from hermes_cinema.admin import app as admin
from hermes_cinema.admin import deps, sources
from hermes_cinema.db.films import upsert_film
from hermes_cinema.sources.letterboxd_csv import import_export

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


def test_import_page(client):
    assert 'name="file"' in client.get("/import", auth=AUTH).text


def test_import_upload(client, export_zip):
    files = {"file": ("letterboxd.zip", export_zip.read_bytes(), "application/zip")}
    response = client.post("/import", auth=AUTH, files=files)
    assert response.status_code == 200
    assert "Import terminé" in response.text
    conn = db.connect(admin.settings.db_path)
    assert conn.execute("SELECT count(*) FROM films").fetchone()[0] == 3


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [("notes.txt", b"x", ".zip"), ("export.zip", b"not a zip", "illisible")],
)
def test_import_rejects_bad_files(client, name, content, message):
    response = client.post("/import", auth=AUTH, files={"file": (name, content)})
    assert message in response.text


@pytest.fixture
def loaded(client, export_zip):
    conn = db.connect(admin.settings.db_path)
    import_export(conn, export_zip)
    conn.close()
    return client


@pytest.mark.parametrize("tab", ["watched", "diary", "watchlist", "films", "cache", "unknown"])
def test_browse_tabs(loaded, tab):
    response = loaded.get("/browse", params={"tab": tab}, auth=AUTH)
    assert response.status_code == 200
    assert "<html" in response.text


def test_browse_search_partial(loaded):
    response = loaded.get(
        "/browse",
        params={"tab": "watched", "q": "alie"},
        headers={"HX-Request": "true", "HX-Target": "table"},
        auth=AUTH,
    )
    assert "<html" not in response.text
    assert "1 résultat" in response.text and "Alien" in response.text
    assert "Heat" not in response.text


def test_sources_page(loaded):
    response = loaded.get("/sources", auth=AUTH)
    assert response.status_code == 200
    assert "Letterboxd (RSS)" in response.text and "letterboxd_csv" in response.text


def test_refresh_source_ok(client, monkeypatch):
    monkeypatch.setattr(sources.letterboxd_rss, "refresh", lambda conn: 7)
    response = client.post("/sources/letterboxd_rss/refresh", auth=AUTH)
    assert "mise à jour terminée" in response.text and "7 entrées lues" in response.text


def test_refresh_source_error(client, monkeypatch):
    def boom(conn):
        raise ValueError("TMDB_API_KEY is not set")

    monkeypatch.setattr(sources.tmdb, "enrich", boom)
    response = client.post("/sources/tmdb/refresh", auth=AUTH)
    assert "échec" in response.text and "TMDB_API_KEY is not set" in response.text


def test_refresh_unknown_source(client):
    assert client.post("/sources/letterboxd_csv/refresh", auth=AUTH).status_code == 404


def test_browse_tab_counts_and_links(loaded):
    conn = db.connect(admin.settings.db_path)
    conn.execute("UPDATE films SET tmdb_id = 348 WHERE lb_title = 'Alien'")
    conn.commit()
    text = loaded.get("/browse", params={"tab": "watched"}, auth=AUTH).text
    assert '<span class="count">2</span>' in text  # 2 watched films
    assert '<span class="count">3</span>' in text  # 3 films
    assert 'href="https://boxd.it/a1"' in text  # Letterboxd URI from CSV
    assert "https://www.themoviedb.org/movie/348" in text
    assert 'href="/films/' in text


def test_film_links_fallback():
    assert deps.film_links(None, 348)[0] == ("Letterboxd", "https://letterboxd.com/tmdb/348/")
    assert deps.film_links(None, None) == []


def test_film_page(loaded):
    conn = db.connect(admin.settings.db_path)
    film_id = conn.execute("SELECT id FROM films WHERE lb_title = 'Alien'").fetchone()[0]
    text = loaded.get(f"/films/{film_id}", auth=AUTH).text
    assert "Alien" in text and "Great, tense." in text and "4.5 / 5" in text
    assert loaded.get("/films/9999", auth=AUTH).status_code == 404


def test_static_assets_are_versioned(client):
    text = client.get("/import", auth=AUTH).text
    assert "/static/admin.css?v=" in text and "/static/htmx.min.js?v=" in text
