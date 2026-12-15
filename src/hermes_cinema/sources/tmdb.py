"""TMDB client and film enrichment (TMDB id resolution + metadata)."""

import json
import sqlite3
import time
from dataclasses import dataclass, field

import httpx

from hermes_cinema.config import settings
from hermes_cinema.db import track_run

BASE_URL = "https://api.themoviedb.org/3"


class TmdbClient:
    """Minimal TMDB v3 client. Accepts a v3 API key or a v4 read access token."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        min_interval: float = 0.05,
    ):
        api_key = api_key or settings.tmdb_api_key
        if not api_key:
            raise ValueError("TMDB_API_KEY is not set")
        is_token = len(api_key) > 40
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={"Authorization": f"Bearer {api_key}"} if is_token else {},
            params={} if is_token else {"api_key": api_key},
            transport=transport,
            timeout=20,
        )
        self._min_interval = min_interval
        self._last_call = 0.0

    def get(self, path: str, **params) -> dict:
        for _ in range(3):
            wait = self._min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            response = self._client.get(path, params=params)
            if response.status_code == 429:
                time.sleep(float(response.headers.get("Retry-After", 1)))
                continue
            response.raise_for_status()
            return response.json()
        response.raise_for_status()
        return response.json()

    def search_movie(self, title: str, year: int | None) -> int | None:
        """Best TMDB id for a Letterboxd (title, year).

        Ranking: exact title match, then release year within one year, then TMDB relevance.
        (Letterboxd years can differ by one from TMDB's primary release date.)
        """
        params = {"query": title, "include_adult": "false"}
        if year:
            params["year"] = year
        results = self.get("/search/movie", **params)["results"]
        if not results:
            return None
        wanted = title.casefold()

        def rank(item: tuple[int, dict]) -> tuple[int, int, int]:
            position, r = item
            titles = {(r.get("title") or "").casefold(), (r.get("original_title") or "").casefold()}
            release = (r.get("release_date") or "")[:4]
            near = bool(year and release.isdigit() and abs(int(release) - year) <= 1)
            return (wanted not in titles, not near, position)

        return min(enumerate(results), key=rank)[1]["id"]

    def search(self, title: str, year: int | None = None, language: str = "fr-FR") -> list[dict]:
        """Raw search results in TMDB order. The year is dropped when it matches nothing."""
        params = {"query": title, "include_adult": "false", "language": language}
        results = self.get("/search/movie", **params, year=year)["results"] if year else []
        return results or self.get("/search/movie", **params)["results"]

    def movie_details(self, tmdb_id: int, language: str = "fr-FR") -> dict:
        return self.get(f"/movie/{tmdb_id}", language=language, append_to_response="credits")

    def watch_providers(self, tmdb_id: int) -> dict:
        """Streaming offers per country (data from JustWatch)."""
        return self.get(f"/movie/{tmdb_id}/watch/providers")


@dataclass
class EnrichReport:
    resolved: int = 0
    enriched: int = 0
    unresolved: list[str] = field(default_factory=list)


def _metadata(details: dict) -> dict:
    crew = details.get("credits", {}).get("crew", [])
    return {
        "title_fr": details.get("title"),
        "original_title": details.get("original_title"),
        "genres": json.dumps([g["name"] for g in details.get("genres", [])], ensure_ascii=False),
        "directors": json.dumps(
            [c["name"] for c in crew if c.get("job") == "Director"], ensure_ascii=False
        ),
        "runtime": details.get("runtime"),
        "overview": details.get("overview") or None,
        "poster_path": details.get("poster_path"),
        "tmdb_rating": details.get("vote_average"),
    }


def enrich(conn: sqlite3.Connection, client: TmdbClient | None = None) -> EnrichReport:
    """Resolve missing TMDB ids, then fetch metadata for films never enriched."""
    client = client or TmdbClient()
    report = EnrichReport()
    with track_run(conn, "tmdb") as run:
        missing = conn.execute(
            "SELECT id, lb_title, lb_year FROM films WHERE tmdb_id IS NULL"
        ).fetchall()
        for film in missing:
            tmdb_id = client.search_movie(film["lb_title"], film["lb_year"])
            taken = (
                tmdb_id
                and conn.execute("SELECT 1 FROM films WHERE tmdb_id = ?", (tmdb_id,)).fetchone()
            )
            if not tmdb_id or taken:
                report.unresolved.append(f"{film['lb_title']} ({film['lb_year']})")
                continue
            with conn:
                conn.execute("UPDATE films SET tmdb_id = ? WHERE id = ?", (tmdb_id, film["id"]))
            report.resolved += 1

        todo = conn.execute(
            "SELECT id, tmdb_id FROM films WHERE tmdb_id IS NOT NULL AND enriched_at IS NULL"
        ).fetchall()
        for film in todo:
            meta = _metadata(client.movie_details(film["tmdb_id"]))
            with conn:
                conn.execute(
                    f"UPDATE films SET {', '.join(f'{k} = :{k}' for k in meta)}, "
                    "enriched_at = datetime('now') WHERE id = :id",
                    meta | {"id": film["id"]},
                )
            report.enriched += 1
        run["items"] = report.resolved + report.enriched
    return report
