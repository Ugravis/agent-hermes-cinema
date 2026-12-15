"""External film data from TMDB (details, French streaming offers) and AlloCiné (showtimes),
cached in SQLite."""

import sqlite3
from collections.abc import Callable, Iterable
from datetime import date

from hermes_cinema import cache
from hermes_cinema.config import settings
from hermes_cinema.links import allocine_url, film_url
from hermes_cinema.sources.allocine import AllocineClient, best_match, normalize_title
from hermes_cinema.sources.tmdb import TmdbClient

REGION = "FR"
POSTER_BASE = "https://image.tmdb.org/t/p/w500"
JUSTWATCH_ATTRIBUTION = "Streaming availability data provided by JustWatch (via TMDB)."
# Offers watchable without paying per film.
INCLUDED = ("flatrate", "free", "ads")
OFFER_TYPES = (*INCLUDED, "rent", "buy")
SHOWTIMES_TTL_HOURS = 12
# Keep tool outputs small: they go into the LLM context.
MAX_PRESS_REVIEWS = 6
MAX_USER_REVIEWS = 4
MAX_REVIEW_CHARS = 200


class Catalog:
    """TMDB and AlloCiné lookups behind a cache. Clients are only built on a cache miss."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        client_factory: Callable[[], TmdbClient] = TmdbClient,
        platforms: str | None = None,
        allocine_factory: Callable[[], AllocineClient] = AllocineClient,
        theater_id: str | None = None,
    ):
        self.conn = conn
        self._client_factory = client_factory
        self._client: TmdbClient | None = None
        self._allocine_factory = allocine_factory
        self._allocine: AllocineClient | None = None
        self.theater_id = settings.allocine_cinema_id if theater_id is None else theater_id
        raw = settings.streaming_platforms if platforms is None else platforms
        self.platforms = [p.strip().casefold() for p in raw.split(",") if p.strip()]

    @property
    def client(self) -> TmdbClient:
        if self._client is None:
            self._client = self._client_factory()
        return self._client

    @property
    def allocine(self) -> AllocineClient:
        if self._allocine is None:
            self._allocine = self._allocine_factory()
        return self._allocine

    def showtimes(self, day: date, theater_id: str | None = None) -> list[dict]:
        """Films and showtimes of a theater (default: ALLOCINE_CINEMA_ID) on a day."""
        theater_id = theater_id or self.theater_id
        if not theater_id:
            raise ValueError("ALLOCINE_CINEMA_ID is not set")
        return cache.cached(
            self.conn,
            f"allocine:showtimes:{theater_id}:{day.isoformat()}",
            lambda: self.allocine.showtimes(theater_id, day),
            SHOWTIMES_TTL_HOURS,
        )

    def week_releases(self, wednesday: date) -> list[dict]:
        """AlloCiné agenda of the release week starting on `wednesday`."""
        return cache.cached(
            self.conn,
            f"allocine:releases:{wednesday.isoformat()}",
            lambda: self.allocine.week_releases(wednesday),
        )

    def reviews(self, title: str, year: int | None = None, allocine_id: int | None = None) -> dict:
        """AlloCiné press and spectator reviews of a film, found by title (and year) or id."""
        if allocine_id is None:
            results = cache.cached(
                self.conn,
                f"allocine:search:{normalize_title(title)}",
                lambda: self.allocine.search(title),
            )
            match = best_match(results, title, year)
            if match is None:
                return {"found": False, "query": title}
            allocine_id, title = match["allocine_id"], match["title"]
        press = cache.cached(
            self.conn,
            f"allocine:press:{allocine_id}",
            lambda: self.allocine.press_reviews(allocine_id),
        )
        users = cache.cached(
            self.conn,
            f"allocine:users:{allocine_id}",
            lambda: self.allocine.user_reviews(allocine_id),
        )
        return {
            "found": True,
            "allocine_id": allocine_id,
            "title": title,
            "url": allocine_url(allocine_id),
            "press": _summary(
                [r | {"excerpt": truncate(r["excerpt"], MAX_REVIEW_CHARS)} for r in press],
                MAX_PRESS_REVIEWS,
            ),
            "spectators": _summary(
                [r | {"text": truncate(r["text"], MAX_REVIEW_CHARS)} for r in users],
                MAX_USER_REVIEWS,
            ),
        }

    def search(self, title: str, year: int | None = None) -> list[dict]:
        """TMDB films matching a title (French or original), in TMDB order."""
        return cache.cached(
            self.conn,
            f"tmdb:search:{normalize_title(title)}:{year or ''}",
            lambda: [_search_result(r) for r in self.client.search(title, year)],
        )

    def movie_details(self, tmdb_id: int) -> dict:
        """Compact French film sheet: titles, year, genres, directors, cast, synopsis, rating."""
        details = cache.cached(
            self.conn, f"tmdb:details:{tmdb_id}", lambda: _details(self.client, tmdb_id)
        )
        return details | {"url": film_url(tmdb_id)}

    def providers(self, tmdb_id: int) -> dict:
        """French offers by type (flatrate, free, ads, rent, buy) and the TMDB watch page."""
        return cache.cached(
            self.conn,
            f"tmdb:providers:{REGION}:{tmdb_id}",
            lambda: _providers(self.client, tmdb_id),
        )

    def subscribed(self, names: Iterable[str]) -> list[str]:
        """Providers matching STREAMING_PLATFORMS (prefix match: 'Netflix' covers its ad tier)."""
        names = list(names)
        if not self.platforms:
            return names
        return [n for n in names if any(n.casefold().startswith(p) for p in self.platforms)]

    def streaming(self, tmdb_ids: Iterable[int]) -> list[dict]:
        """Films among `tmdb_ids` watchable on a subscribed platform in France, input order kept."""
        available = []
        for tmdb_id in dict.fromkeys(tmdb_ids):
            offers = self.providers(tmdb_id)
            included = list(dict.fromkeys(n for t in INCLUDED for n in offers.get(t, [])))
            platforms = self.subscribed(included)
            if platforms:
                available.append(
                    {
                        "tmdb_id": tmdb_id,
                        "title": self.title(tmdb_id),
                        "url": film_url(tmdb_id),
                        "platforms": platforms,
                        "link": offers.get("link"),
                    }
                )
        return available

    def title(self, tmdb_id: int) -> str | None:
        row = self.conn.execute(
            "SELECT coalesce(title_fr, lb_title) FROM films WHERE tmdb_id = ?", (tmdb_id,)
        ).fetchone()
        return row[0] if row else self.movie_details(tmdb_id)["title"]


def truncate(text: str | None, max_len: int) -> str | None:
    return text if not text or len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def _summary(reviews: list[dict], limit: int) -> dict:
    """Count and average over all reviews, plus the first `limit` of them."""
    ratings = [r["rating"] for r in reviews if r.get("rating") is not None]
    return {
        "count": len(reviews),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "reviews": reviews[:limit],
    }


def _search_result(r: dict) -> dict:
    release = r.get("release_date") or ""
    return {
        "tmdb_id": r["id"],
        "title": r.get("title"),
        "original_title": r.get("original_title"),
        "year": int(release[:4]) if release else None,
        "url": film_url(r["id"]),
    }


def _details(client: TmdbClient, tmdb_id: int) -> dict:
    d = client.movie_details(tmdb_id)
    credits = d.get("credits", {})
    return {
        "tmdb_id": tmdb_id,
        "title": d.get("title"),
        "original_title": d.get("original_title"),
        "year": int(d["release_date"][:4]) if d.get("release_date") else None,
        "release_date": d.get("release_date") or None,
        "genres": [g["name"] for g in d.get("genres", [])],
        "directors": [c["name"] for c in credits.get("crew", []) if c.get("job") == "Director"],
        "cast": [c["name"] for c in credits.get("cast", [])[:5]],
        "runtime": d.get("runtime"),
        "overview": d.get("overview") or None,
        "tmdb_rating": d.get("vote_average"),
        "tmdb_votes": d.get("vote_count"),
        "poster": f"{POSTER_BASE}{d['poster_path']}" if d.get("poster_path") else None,
    }


def _providers(client: TmdbClient, tmdb_id: int) -> dict:
    region = client.watch_providers(tmdb_id).get("results", {}).get(REGION, {})
    offers: dict = {"link": region.get("link")}
    for kind in OFFER_TYPES:
        offers[kind] = [p["provider_name"] for p in region.get(kind, [])]
    return offers
