import json

import httpx

from hermes_cinema import taste, tonight
from hermes_cinema.catalog import Catalog
from hermes_cinema.db.films import upsert_film, upsert_user_film
from hermes_cinema.scoring import NEUTRAL, tmdb_genres
from hermes_cinema.sources.tmdb import TmdbClient


def film(conn, title, tmdb_id, genres, directors, tmdb_rating=None, overview=None):
    film_id = upsert_film(conn, title, 2000, tmdb_id=tmdb_id)
    conn.execute(
        "UPDATE films SET genres = ?, directors = ?, tmdb_rating = ?, overview = ? WHERE id = ?",
        (json.dumps(genres), json.dumps(directors), tmdb_rating, overview, film_id),
    )
    return film_id


def seen(conn, *args, rating):
    upsert_user_film(conn, film(conn, *args), watched=1, rating=rating)


def test_affinities(conn):
    seen(conn, "A", 1, ["Horror"], ["Carpenter"], rating=5.0)
    seen(conn, "B", 2, ["Horror", "Comedy"], ["Carpenter"], rating=4.0)
    seen(conn, "C", 3, ["Comedy"], ["Nobody"], rating=1.0)
    aff = taste.affinities(conn)
    assert round(aff["average"], 2) == 3.33
    assert aff["genres"]["Horror"] > aff["average"] > aff["genres"]["Comedy"]
    assert aff["directors"]["Carpenter"] == 3.92  # (2 * 4.5 + 2 * 3.33) / (2 + 2)


def test_score_defaults():
    aff = {"average": 3.0, "genres": {"Horror": 4.0}, "directors": {"Carpenter": 5.0}}
    s = tonight.score(
        {"genres": ["Horror", "Drama"], "directors": ["Carpenter", "X"], "tmdb_rating": 8.0}, aff
    )
    assert (s["genres"], s["directors"], s["rating"]) == (3.5, 5.0, 4.0)
    assert s["score"] == round(0.4 * 3.5 + 0.3 * 5.0 + 0.3 * 4.0, 2)
    empty = tonight.score({"genres": [], "directors": [], "tmdb_rating": None}, {**aff})
    assert empty["score"] == 3.0
    no_ratings = tonight.score(
        {"genres": [], "directors": [], "tmdb_rating": None},
        {"average": None, "genres": {}, "directors": {}},
    )
    assert no_ratings["score"] == NEUTRAL


def test_candidates(conn):
    seen(conn, "Halloween", 10, ["Horror"], ["Carpenter"], rating=5.0)
    seen(conn, "Bad comedy", 11, ["Comedy"], ["Nobody"], rating=1.0)
    wl = {
        20: film(conn, "The Thing", 20, ["Horror"], ["Carpenter"], 8.1, "x" * 500),
        21: film(conn, "Some comedy", 21, ["Comedy"], ["Other"], 7.0),
        22: film(conn, "Not streaming", 22, ["Horror"], ["Carpenter"], 9.0),
        23: film(conn, "No tmdb", None, ["Horror"], []),
    }
    for film_id in wl.values():
        conn.execute(
            "INSERT INTO watchlist (film_id, added_on) VALUES (?, '2026-12-01')", (film_id,)
        )

    providers = {
        20: {"FR": {"flatrate": [{"provider_name": "Netflix"}]}},
        21: {"FR": {"flatrate": [{"provider_name": "Canal+"}]}},
        22: {"FR": {"buy": [{"provider_name": "Apple TV"}]}},
    }

    def handler(request):
        tmdb_id = int(request.url.path.split("/")[3])
        return httpx.Response(200, json={"results": providers[tmdb_id]})

    catalog = Catalog(
        conn,
        lambda: TmdbClient("k", transport=httpx.MockTransport(handler), min_interval=0),
        platforms="",
    )
    result = tonight.candidates(conn, catalog, streaming=True)
    assert (result["watchlist_size"], result["available"]) == (3, 2)
    top, second = result["candidates"]
    assert (top["title"], second["title"]) == ("The Thing", "Some comedy")
    assert top["matching_favourite_genres"] == ["Horror"]
    assert top["known_directors"] == {"Carpenter": top["pre_score"]["directors"]}
    assert top["platforms"] == ["Netflix"]
    assert len(top["overview"]) == 400 and top["overview"].endswith("…")
    assert top["url"] == "https://letterboxd.com/tmdb/20"
    assert tonight.candidates(conn, catalog, limit=1, streaming=True)["candidates"] == [top]


def test_candidates_without_streaming(conn):
    for tmdb_id in (20, 21):
        film_id = film(conn, f"Film {tmdb_id}", tmdb_id, ["Horror"], [], tmdb_id / 3)
        conn.execute("INSERT INTO watchlist (film_id) VALUES (?)", (film_id,))

    def no_client():
        raise AssertionError("no provider lookup when streaming is off")

    result = tonight.candidates(conn, Catalog(conn, no_client, platforms=""), streaming=False)
    assert (result["streaming"], result["available"]) == (False, 2)
    assert [f["tmdb_id"] for f in result["candidates"]] == [21, 20]
    assert "platforms" not in result["candidates"][0]


def test_tmdb_genres():
    assert tmdb_genres(["Comédie dramatique", "Drame", "Epouvante-horreur", "Inconnu"]) == [
        "Comédie",
        "Drame",
        "Horreur",
        "Inconnu",
    ]
