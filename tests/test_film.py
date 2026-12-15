import httpx

from hermes_cinema import film
from hermes_cinema.catalog import Catalog
from hermes_cinema.db.films import upsert_diary_entry, upsert_film, upsert_user_film
from hermes_cinema.sources.tmdb import TmdbClient

RESULTS = [
    {"id": 3, "title": "Dune : Troisième partie", "release_date": "2026-12-16"},
    {"id": 1, "title": "Dune", "original_title": "Dune: Part One", "release_date": "2021-09-15"},
    {"id": 2, "title": "Dune", "original_title": "Dune", "release_date": "1984-12-14"},
    {"id": 4, "title": "Dune", "release_date": ""},
]


def catalog(conn):
    def handler(request):
        if request.url.path.endswith("/search/movie"):
            params = request.url.params
            found = params["query"] == "dune" and params.get("year") != "1900"
            return httpx.Response(200, json={"results": RESULTS if found else []})
        tmdb_id = int(request.url.path.split("/")[-1])
        return httpx.Response(
            200, json={"title": f"Film {tmdb_id}", "poster_path": "/p.jpg", "vote_average": 8.0}
        )

    return Catalog(
        conn, lambda: TmdbClient("k", transport=httpx.MockTransport(handler), min_interval=0)
    )


def test_sheet_picks_exact_title_then_year(conn):
    sheet = film.sheet(conn, catalog(conn), "dune")
    assert (sheet["found"], sheet["tmdb_id"]) == (True, 1)
    assert sheet["url"] == "https://letterboxd.com/tmdb/1"
    assert sheet["poster"].endswith("/p.jpg")
    assert [a["tmdb_id"] for a in sheet["alternatives"]] == [2, 4, 3]
    assert sheet["personal"] == {
        "watched": False,
        "rating": None,
        "liked": False,
        "in_watchlist": False,
        "viewings": [],
    }
    assert film.sheet(conn, catalog(conn), "dune", 1984)["tmdb_id"] == 2
    assert film.sheet(conn, catalog(conn), "dune", 1900)["found"] is True  # wrong year ignored
    assert film.sheet(conn, catalog(conn), "dune", tmdb_id=3)["alternatives"] == []


def test_sheet_prefers_known_film_and_shows_history(conn):
    film_id = upsert_film(conn, "Dune", 1984, tmdb_id=2)
    upsert_user_film(conn, film_id, watched=1, rating=2.5)
    upsert_diary_entry(conn, film_id, "2026-01-02", source="csv", rating=2.5, review="Kitsch.")
    sheet = film.sheet(conn, catalog(conn), "dune")
    assert sheet["tmdb_id"] == 2
    assert (sheet["personal"]["watched"], sheet["personal"]["rating"]) == (True, 2.5)
    assert sheet["personal"]["viewings"] == [
        {"watched_on": "2026-01-02", "rating": 2.5, "rewatch": False, "review": "Kitsch."}
    ]


def test_sheet_not_found(conn):
    assert film.sheet(conn, catalog(conn), "nope") == {"found": False, "query": "nope"}
