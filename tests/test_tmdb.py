import json

import httpx

from hermes_cinema.db.films import upsert_film
from hermes_cinema.sources.tmdb import TmdbClient, enrich

SEARCH = {
    "Alien": [
        {"id": 999, "title": "Alien", "release_date": "2003-01-01"},
        {"id": 348, "title": "Alien", "release_date": "1979-05-25"},
    ],
    # Exact title one year off beats a same-year partial match.
    "Guru": [
        {"id": 1, "title": "Love Guru", "release_date": "2025-06-06"},
        {"id": 2, "title": "Guru", "original_title": "Gourou", "release_date": "2026-01-28"},
    ],
    "Squid Game": [],
}
DETAILS = {
    348: {
        "title": "Alien, le huitième passager",
        "original_title": "Alien",
        "genres": [{"name": "Horreur"}, {"name": "Science-Fiction"}],
        "credits": {"crew": [{"job": "Director", "name": "Ridley Scott"}, {"job": "Writer"}]},
        "runtime": 117,
        "overview": "Un vaisseau…",
        "poster_path": "/alien.jpg",
        "vote_average": 8.2,
    },
    2: {"title": "Gourou", "genres": [], "credits": {"crew": []}},
    949: {"title": "Heat", "original_title": "Heat", "genres": [], "credits": {"crew": []}},
}


def handler(request: httpx.Request) -> httpx.Response:
    assert request.url.params["api_key"] == "k"
    if request.url.path == "/3/search/movie":
        return httpx.Response(200, json={"results": SEARCH[request.url.params["query"]]})
    tmdb_id = int(request.url.path.rsplit("/", 1)[1])
    assert request.url.params["language"] == "fr-FR"
    return httpx.Response(200, json=DETAILS[tmdb_id])


def client() -> TmdbClient:
    return TmdbClient("k", transport=httpx.MockTransport(handler), min_interval=0)


def test_enrich(conn):
    alien = upsert_film(conn, "Alien", 1979)
    upsert_film(conn, "Squid Game", 2021)
    guru = upsert_film(conn, "Guru", 2025)
    upsert_film(conn, "Heat", 1995, tmdb_id=949)

    report = enrich(conn, client())
    assert (report.resolved, report.enriched) == (2, 3)
    assert report.unresolved == ["Squid Game (2021)"]

    row = conn.execute("SELECT * FROM films WHERE id = ?", (alien,)).fetchone()
    assert row["tmdb_id"] == 348  # exact year preferred over first result
    assert row["title_fr"] == "Alien, le huitième passager"
    assert json.loads(row["genres"]) == ["Horreur", "Science-Fiction"]
    assert json.loads(row["directors"]) == ["Ridley Scott"]
    assert (row["runtime"], row["tmdb_rating"]) == (117, 8.2)
    assert row["enriched_at"]
    assert conn.execute("SELECT tmdb_id FROM films WHERE id = ?", (guru,)).fetchone()[0] == 2

    again = enrich(conn, client())
    assert (again.resolved, again.enriched) == (0, 0)
