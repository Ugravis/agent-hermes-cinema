"""MCP server `letterboxd-taste`: personal Letterboxd data for Hermes (stdio)."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date

from mcp.server.mcpserver import MCPServer

from hermes_cinema import db, taste
from hermes_cinema.config import settings

server = MCPServer(
    "letterboxd-taste",
    instructions=(
        "Personal film data from the user's Letterboxd account: diary of viewings, watchlist, "
        "written reviews, statistics and taste profile. Ratings are out of 5 in half-star steps. "
        "The user's own written reviews (get_reviews) say why they liked or disliked a film: use "
        "them to choose and explain recommendations. Link every film you mention to its `url`. "
        "Data is refreshed from Letterboxd RSS; call refresh_from_rss before a recap."
    ),
)


@contextmanager
def _conn() -> Iterator:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def _check_date(value: str | None, name: str) -> None:
    if value is not None:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD), got {value!r}") from exc


@server.tool()
def get_diary(date_from: str | None = None, date_to: str | None = None, limit: int = 100) -> dict:
    """Films watched between two ISO dates (inclusive), most recent first.

    Each entry has the viewing date, rating (0.5-5, or null), rewatch, liked, review,
    and the film's title, year, TMDB id, genres, directors and runtime.
    """
    _check_date(date_from, "date_from")
    _check_date(date_to, "date_to")
    with _conn() as conn:
        entries = taste.diary(conn, date_from, date_to, limit=max(1, min(limit, 1000)))
    return {"count": len(entries), "entries": entries}


@server.tool()
def get_reviews(date_from: str | None = None, date_to: str | None = None, limit: int = 60) -> dict:
    """The user's own written Letterboxd reviews, most recent first, optionally between two ISO
    dates (inclusive). Each has the text, rating, liked, and the film's title, year, genres and
    directors. Read them to learn what the user praises or criticises beyond the ratings."""
    _check_date(date_from, "date_from")
    _check_date(date_to, "date_to")
    with _conn() as conn:
        entries = taste.reviews(conn, date_from, date_to, limit=max(1, min(limit, 200)))
    return {"count": len(entries), "reviews": entries}


@server.tool()
def get_watchlist() -> dict:
    """Films the user wants to watch, most recently added first, with TMDB ids and metadata."""
    with _conn() as conn:
        films = taste.watchlist(conn)
    return {"count": len(films), "films": films}


@server.tool()
def get_stats(period: str) -> dict:
    """Viewing statistics for a period: counts, average rating, rating distribution,
    top genres and directors, best and worst rated films, and the breakdown by month when
    the viewings span several months.

    period (required, the only argument): this_week, last_week, this_month, last_month,
    this_year, last_year, all,
    a year ("2026") or a month ("2026-03"). Weeks start on Monday.
    """
    with _conn() as conn:
        return taste.stats(conn, period)


@server.tool()
def get_taste_profile() -> dict:
    """All-time tastes: favourite and least liked genres, favourite directors (scored by
    average rating, weighted by count), favourite films (rated 4.5+ or liked)."""
    with _conn() as conn:
        return taste.taste_profile(conn)


@server.tool()
def refresh_from_rss() -> dict:
    """Pull the latest diary entries from the Letterboxd RSS feed, then fetch TMDB metadata
    for new films. Returns the number of feed entries and the enrichment report."""
    from hermes_cinema.sources.letterboxd_rss import refresh
    from hermes_cinema.sources.tmdb import enrich

    with _conn() as conn:
        result: dict = {"rss_entries": refresh(conn)}
        if not settings.tmdb_api_key:
            result["enrich"] = "skipped: TMDB_API_KEY is not set"
            return result
        try:
            result["enrich"] = asdict(enrich(conn))
        except Exception as exc:  # RSS data is saved; report enrichment failure only.
            result["enrich"] = f"error: {type(exc).__name__}: {exc}"
    return result


def main() -> None:
    server.run("stdio")
