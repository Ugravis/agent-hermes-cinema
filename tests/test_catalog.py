import asyncio
import json
from contextlib import nullcontext

import httpx

from hermes_cinema import cache
from hermes_cinema.catalog import Catalog
from hermes_cinema.config import settings
from hermes_cinema.db.films import upsert_film
from hermes_cinema.sources.tmdb import TmdbClient

PROVIDERS = {
    348: {
        "FR": {
            "link": "https://www.themoviedb.org/movie/348/watch?locale=FR",
            "flatrate": [{"provider_name": "Disney Plus"}, {"provider_name": "Canal+"}],
            "rent": [{"provider_name": "Apple TV"}],
        },
        "US": {"flatrate": [{"provider_name": "Hulu"}]},
    },
    949: {"FR": {"rent": [{"provider_name": "Apple TV"}]}},  # rental only
    1: {"FR": {"ads": [{"provider_name": "Netflix basic with Ads"}]}},
}
DETAILS = {
    1: {
        "title": "Un film",
        "original_title": "A Film",
        "release_date": "2024-03-01",
        "genres": [{"name": "Drame"}],
        "credits": {
            "crew": [{"job": "Director", "name": "Jane Doe"}],
            "cast": [{"name": f"Actor {i}"} for i in range(8)],
        },
        "runtime": 101,
        "overview": "",
        "vote_average": 7.1,
        "vote_count": 1200,
        "poster_path": "/p.jpg",
    }
}


def make_factory(calls: list):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        parts = request.url.path.split("/")
        tmdb_id = int(parts[3])
        if request.url.path.endswith("/watch/providers"):
            return httpx.Response(200, json={"id": tmdb_id, "results": PROVIDERS[tmdb_id]})
        return httpx.Response(200, json=DETAILS[tmdb_id])

    return lambda: TmdbClient("k", transport=httpx.MockTransport(handler), min_interval=0)


def test_cache_roundtrip_and_expiry(conn):
    assert cache.get(conn, "k") is None
    cache.put(conn, "k", {"a": "é"})
    assert cache.get(conn, "k") == {"a": "é"}
    cache.put(conn, "old", [1], ttl_hours=-1)
    assert cache.get(conn, "old") is None
    assert cache.purge_expired(conn) == 1


def test_streaming_filters_and_caches(conn):
    upsert_film(conn, "Alien", 1979, tmdb_id=348)
    calls = []
    catalog = Catalog(conn, make_factory(calls), platforms="")
    films = catalog.streaming([348, 949, 1, 348])
    assert [(f["tmdb_id"], f["title"], f["platforms"]) for f in films] == [
        (348, "Alien", ["Disney Plus", "Canal+"]),
        (1, "Un film", ["Netflix basic with Ads"]),
    ]
    assert films[0]["link"].endswith("locale=FR")
    n = len(calls)
    Catalog(conn, make_factory(calls), platforms="").streaming([348, 949, 1])
    assert len(calls) == n  # second pass fully served from cache


def test_streaming_subscriptions(conn):
    upsert_film(conn, "Alien", 1979, tmdb_id=348)
    catalog = Catalog(conn, make_factory([]), platforms="netflix, Canal+")
    assert [(f["tmdb_id"], f["platforms"]) for f in catalog.streaming([348, 1])] == [
        (348, ["Canal+"]),
        (1, ["Netflix basic with Ads"]),
    ]


def test_cache_hit_needs_no_client(conn):
    cache.put(conn, "tmdb:providers:FR:5", {"link": None, "flatrate": ["Max"]})

    def no_client():
        raise AssertionError("client should not be built")

    assert Catalog(conn, no_client, platforms="").providers(5)["flatrate"] == ["Max"]


def test_movie_details(conn):
    d = Catalog(conn, make_factory([]), platforms="").movie_details(1)
    assert (d["title"], d["year"], d["directors"], d["runtime"]) == (
        "Un film",
        2024,
        ["Jane Doe"],
        101,
    )
    assert d["cast"] == [f"Actor {i}" for i in range(5)]
    assert d["overview"] is None
    assert d["poster"].endswith("/p.jpg")


def test_mcp_catalog_server(conn, monkeypatch):
    from hermes_cinema.mcp_servers.cinema_catalog import server

    monkeypatch.setattr(
        server, "_catalog", lambda: nullcontext(Catalog(conn, make_factory([]), platforms=""))
    )
    names = {t.name for t in asyncio.run(server.server.list_tools())}
    assert {"movie_details", "film_sheet"} <= names
    assert ("streaming_candidates" in names) is settings.streaming_enabled
    result = asyncio.run(server.server.call_tool("movie_details", {"tmdb_id": 1}))
    assert json.loads(result.content[0].text)["url"] == "https://letterboxd.com/tmdb/1"
    payload = server.streaming_candidates([1, 949])
    assert payload["count"] == 1
    assert "JustWatch" in payload["attribution"]
