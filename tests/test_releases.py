import json
from datetime import date

import pytest

from hermes_cinema import cache, releases
from hermes_cinema.catalog import Catalog
from hermes_cinema.db.films import upsert_film, upsert_user_film


@pytest.mark.parametrize(
    ("today", "wednesday"),
    [
        (date(2026, 12, 16), date(2026, 12, 16)),  # Wednesday
        (date(2026, 12, 15), date(2026, 12, 9)),  # Tuesday: previous week
        (date(2026, 12, 20), date(2026, 12, 16)),  # Sunday
    ],
)
def test_release_wednesday(today, wednesday):
    assert releases.release_wednesday(today) == wednesday


def card(allocine_id, title, released, genres, directors, press=None):
    return {
        "allocine_id": allocine_id,
        "title": title,
        "release_date": released,
        "runtime": None,
        "genres": genres,
        "directors": directors,
        "cast": [],
        "press_rating": press,
        "user_rating": None,
        "synopsis": None,
    }


def test_week_releases(conn):
    liked = upsert_film(conn, "Halloween", 1978, tmdb_id=1)
    conn.execute(
        "UPDATE films SET genres = ?, directors = ? WHERE id = ?",
        (json.dumps(["Horreur"]), json.dumps(["John Carpenter"]), liked),
    )
    upsert_user_film(conn, liked, watched=1, rating=5.0)
    wished = upsert_film(conn, "Le Facteur humain", 2026)
    conn.execute("INSERT INTO watchlist (film_id) VALUES (?)", (wished,))

    cache.put(
        conn,
        "allocine:releases:2026-12-16",
        [
            card(1, "Some drama", "2026-12-16", ["Drame"], ["Nobody"], press=2.0),
            card(2, "Night terror", "2026-12-16", ["Epouvante-horreur"], ["John Carpenter"], 4.0),
            card(3, "Le Facteur Humain", "2026-12-18", ["Thriller"], []),
            card(4, "Old classic", "1961-05-17", ["Drame"], []),
        ],
    )
    show = {"time": "20:00", "version": "VF", "experience": []}
    cache.put(
        conn,
        "allocine:showtimes:P0001:2026-12-17",
        [{"allocine_id": 2, "showtimes": [show]}, {"allocine_id": 9, "showtimes": [show]}],
    )
    cache.put(conn, "allocine:showtimes:P0001:2026-12-18", [])

    def no_client():
        raise AssertionError("everything is cached")

    catalog = Catalog(conn, platforms="", allocine_factory=no_client, theater_id="P0001")
    result = releases.week_releases(conn, catalog, today=date(2026, 12, 17), showtime_days=2)
    assert result["week"] == {"from": "2026-12-16", "to": "2026-12-22"}
    assert result["showtimes_from"] == "2026-12-17"
    assert [f["allocine_id"] for f in result["releases"]] == [3, 2, 1]
    first, horror, drama = result["releases"]
    assert first["in_watchlist"] is True
    assert first["url"] == "https://www.allocine.fr/film/fichefilm_gen_cfilm=3.html"
    assert horror["genres"] == ["Epouvante-horreur"]
    assert horror["matching_favourite_genres"] == ["Horreur"]
    assert horror["known_directors"] == {"John Carpenter": horror["pre_score"]["directors"]}
    assert horror["local_showtimes"] == {"2026-12-17": ["20:00 VF"]}
    assert drama["local_showtimes"] == {}
    assert horror["pre_score"]["score"] > drama["pre_score"]["score"]
    assert [f["allocine_id"] for f in result["rereleases"]] == [4]


def test_week_releases_without_cinema(conn):
    cache.put(conn, "allocine:releases:2026-12-16", [])
    catalog = Catalog(conn, platforms="", allocine_factory=lambda: None, theater_id="")
    result = releases.week_releases(conn, catalog, today=date(2026, 12, 16))
    assert result["showtimes_from"] is None and result["releases"] == []
