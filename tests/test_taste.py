import asyncio
import json
from contextlib import nullcontext
from datetime import date

import pytest

from hermes_cinema import taste
from hermes_cinema.db.films import upsert_diary_entry, upsert_film, upsert_user_film

TODAY = date(2026, 12, 15)  # a Tuesday


def add_film(conn, title, year, genres, directors, runtime=100):
    film_id = upsert_film(conn, title, year, tmdb_id=hash(title) % 100000)
    conn.execute(
        "UPDATE films SET genres = ?, directors = ?, runtime = ? WHERE id = ?",
        (json.dumps(genres), json.dumps(directors), runtime, film_id),
    )
    return film_id


def watch(conn, film_id, watched_on, rating=None, **kw):
    upsert_diary_entry(conn, film_id, watched_on, source="csv", rating=rating, **kw)
    upsert_user_film(conn, film_id, watched=1, rating=rating)


@pytest.fixture
def seeded(conn):
    alien = add_film(conn, "Alien", 1979, ["Horror", "Science Fiction"], ["Ridley Scott"], 117)
    blade = add_film(conn, "Blade Runner", 1982, ["Science Fiction"], ["Ridley Scott"], 117)
    heat = add_film(conn, "Heat", 1995, ["Crime", "Drama"], ["Michael Mann"], 170)
    dune = add_film(conn, "Dune", 2021, ["Science Fiction"], ["Denis Villeneuve"], 155)
    watch(conn, alien, "2026-12-14", 4.5, liked=True)
    watch(conn, blade, "2026-12-08", 5.0)
    watch(conn, heat, "2026-11-20", 3.0, rewatch=True)
    conn.execute("INSERT INTO watchlist (film_id, added_on) VALUES (?, '2026-12-01')", (dune,))
    conn.commit()
    return conn


@pytest.mark.parametrize(
    ("period", "bounds"),
    [
        ("this_week", ("2026-12-14", "2026-12-15")),
        ("last_week", ("2026-12-07", "2026-12-13")),
        ("this_month", ("2026-12-01", "2026-12-15")),
        ("last_month", ("2026-11-01", "2026-11-30")),
        ("last_year", ("2025-01-01", "2025-12-31")),
        ("2026-02", ("2026-02-01", "2026-02-28")),
        ("2026-12", ("2026-12-01", "2026-12-31")),
        ("2025", ("2025-01-01", "2025-12-31")),
        ("all", (None, None)),
    ],
)
def test_period_bounds(period, bounds):
    assert taste.period_bounds(period, TODAY) == bounds


def test_period_bounds_rejects_unknown():
    with pytest.raises(ValueError):
        taste.period_bounds("fortnight", TODAY)


def test_diary_range(seeded):
    entries = taste.diary(seeded, "2026-12-01", "2026-12-31")
    assert [e["title"] for e in entries] == ["Alien", "Blade Runner"]
    assert entries[0]["liked"] is True
    assert entries[0]["genres"] == ["Horror", "Science Fiction"]
    assert len(taste.diary(seeded)) == 3


def test_watchlist(seeded):
    assert [(f["title"], f["added_on"]) for f in taste.watchlist(seeded)] == [
        ("Dune", "2026-12-01")
    ]


def test_stats_month(seeded):
    s = taste.stats(seeded, "this_month", TODAY)
    assert s["period"] == {"name": "this_month", "from": "2026-12-01", "to": "2026-12-15"}
    assert (s["viewings"], s["films"], s["rewatches"], s["liked"]) == (2, 2, 0, 1)
    assert s["average_rating"] == 4.75
    assert s["runtime_minutes"] == 234
    assert s["rating_distribution"] == {"4.5": 1, "5.0": 1}
    assert s["top_genres"][0]["name"] == "Science Fiction"
    assert s["top_genres"][0]["count"] == 2
    assert s["top_directors"] == [
        {"name": "Ridley Scott", "count": 2, "avg_rating": 4.75, "score": 4.75}
    ]
    assert [b["title"] for b in s["best_rated"]] == ["Blade Runner", "Alien"]


def test_stats_empty_period(seeded):
    s = taste.stats(seeded, "2020", TODAY)
    assert s["viewings"] == 0
    assert s["average_rating"] is None
    assert s["top_genres"] == [] and s["best_rated"] == []


def test_stats_by_month(seeded):
    s = taste.stats(seeded, "2026", TODAY)
    assert s["by_month"] == [
        {"month": "2026-11", "viewings": 1, "average_rating": 3.0},
        {"month": "2026-12", "viewings": 2, "average_rating": 4.75},
    ]
    assert s["busiest_month"]["month"] == "2026-12"
    assert s["best_rated_month"] is None  # no month has 3 viewings
    assert (s["runtime"], s["rating_stars"]) == ("6 h 44", "★★★★★ ×1 · ★★★★½ ×1 · ★★★ ×1")
    assert s["worst_rated"][0]["title"] == "Heat"
    assert s["best_rated"][0]["url"].startswith("https://letterboxd.com/tmdb/")
    assert "by_month" not in taste.stats(seeded, "this_month", TODAY)


def test_reviews(seeded):
    ids = {r["lb_title"]: r["id"] for r in seeded.execute("SELECT id, lb_title FROM films")}
    seeded.execute("UPDATE films SET lb_uri = 'https://boxd.it/a1' WHERE lb_title = 'Alien'")
    watch(seeded, ids["Alien"], "2026-12-14", 4.5, review="Tense. " * 200)
    watch(seeded, ids["Heat"], "2026-11-20", 3.0, review="Too long.")
    alien, heat = taste.reviews(seeded)
    assert (alien["title"], alien["url"], alien["liked"]) == ("Alien", "https://boxd.it/a1", True)
    assert len(alien["review"]) == taste.MAX_OWN_REVIEW_CHARS
    assert (heat["review"], heat["rating"]) == ("Too long.", 3.0)
    assert [r["title"] for r in taste.reviews(seeded, date_to="2026-11-30")] == ["Heat"]


def test_taste_profile(seeded):
    p = taste.taste_profile(seeded)
    assert (p["films_watched"], p["films_rated"]) == (3, 3)
    assert p["average_rating"] == 4.17
    assert p["favourite_genres"] == []  # no genre has 3 rated films
    assert [d["name"] for d in p["favourite_directors"]] == ["Ridley Scott"]
    assert [f["title"] for f in p["favourite_films"]] == ["Blade Runner", "Alien"]


def test_mcp_server_tools(seeded, monkeypatch):
    from hermes_cinema.mcp_servers.letterboxd_taste import server

    monkeypatch.setattr(server, "_conn", lambda: nullcontext(seeded))
    names = {t.name for t in asyncio.run(server.server.list_tools())}
    assert names == {
        "get_diary",
        "get_reviews",
        "get_watchlist",
        "get_stats",
        "get_taste_profile",
        "refresh_from_rss",
    }
    stats = next(t for t in asyncio.run(server.server.list_tools()) if t.name == "get_stats")
    # A default would silently turn a misnamed argument into another period's recap.
    assert stats.input_schema["required"] == ["period"]
    result = asyncio.run(server.server.call_tool("get_watchlist", {}))
    assert json.loads(result.content[0].text)["count"] == 1
