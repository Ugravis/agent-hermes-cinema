"""MCP server `cinema-catalog`: external film data (TMDB, AlloCiné) for Hermes (stdio)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from mcp.server.mcpserver import MCPServer

from hermes_cinema import db, releases, tonight
from hermes_cinema.catalog import JUSTWATCH_ATTRIBUTION, Catalog

server = MCPServer(
    "cinema-catalog",
    instructions=(
        "External film data for France: TMDB film sheets, streaming availability, "
        "local cinema showtimes, weekly releases and reviews (AlloCiné) and "
        "tonight's watchlist picks. "
        "When showing streaming platforms to the user, credit JustWatch."
    ),
)


@contextmanager
def _catalog() -> Iterator[Catalog]:
    conn = db.connect()
    try:
        yield Catalog(conn)
    finally:
        conn.close()


@server.tool()
def movie_details(tmdb_id: int) -> dict:
    """French film sheet from TMDB: title, original title, year, genres, directors, main cast,
    runtime, synopsis, TMDB rating and poster URL."""
    with _catalog() as catalog:
        return catalog.movie_details(tmdb_id)


@server.tool()
def streaming_candidates(tmdb_ids: list[int]) -> dict:
    """Which of these films can be watched now in France on the user's streaming subscriptions
    (subscription, free or with ads; rentals excluded). Returns platforms and a watch link."""
    with _catalog() as catalog:
        films = catalog.streaming(tmdb_ids[:200])
    return {"count": len(films), "films": films, "attribution": JUSTWATCH_ATTRIBUTION}


@server.tool()
def tonight_candidates(limit: int = 15) -> dict:
    """« Ce soir »: films from the user's watchlist streamable tonight on their subscriptions,
    ranked by a deterministic pre-score (genre and director affinity from their ratings,
    TMDB rating). Each candidate has platforms, synopsis, score breakdown and the favourite
    genres or known directors it matches. Pick the best 5 from these."""
    with _catalog() as catalog:
        result = tonight.candidates(catalog.conn, catalog, limit=max(1, min(limit, 30)))
    return result | {"attribution": JUSTWATCH_ATTRIBUTION}


def compact_showtimes(times: list[dict]) -> list[str]:
    """[{time, version, experience}] -> ["14:00 VF", "20:30 VOST ICE"]."""
    return [" ".join([t["time"], t["version"], *t["experience"]]) for t in times]


@server.tool()
def showtimes(day: str | None = None, cinema_id: str | None = None) -> dict:
    """Films and showtimes at the user's local CGR cinema (from AlloCiné) on a day.

    day: ISO date (YYYY-MM-DD), default today. cinema_id: another AlloCiné theater id.
    Each showtime reads "HH:MM VERSION [EXPERIENCE…]", VF/VO/VOST.
    """
    when = date.fromisoformat(day) if day else date.today()
    with _catalog() as catalog:
        films = catalog.showtimes(when, cinema_id)
    return {
        "date": when.isoformat(),
        "count": len(films),
        "films": [f | {"showtimes": compact_showtimes(f["showtimes"])} for f in films],
    }


@server.tool()
def releases_this_week(showtime_days: int = 3) -> dict:
    """New films in French theaters this release week (Wednesday to Tuesday), from AlloCiné.

    Each film has genres, directors, cast, synopsis, press and spectator ratings (out of 5),
    a pre-score against the user's tastes, whether it is on their watchlist, and its showtimes
    at the local CGR for the next `showtime_days` days (empty when not shown there).
    Watchlist films come first, then by pre-score. Re-releases of old films are listed apart.
    """
    with _catalog() as catalog:
        return releases.week_releases(
            catalog.conn, catalog, showtime_days=max(0, min(showtime_days, 7))
        )


@server.tool()
def reviews(title: str, year: int | None = None, allocine_id: int | None = None) -> dict:
    """Press and spectator reviews of a film from AlloCiné, to summarise what critics say.

    Give the French title (and the year to disambiguate), or an `allocine_id` from
    showtimes or releases_this_week. Returns the average rating out of 5 and excerpts for the
    press (all reviews) and spectators (latest page of reviews only). `found` is false when
    no film matches the title.
    """
    with _catalog() as catalog:
        return catalog.reviews(title, year, allocine_id)


@server.tool()
def source_health() -> dict:
    """Live check of every data source (Letterboxd RSS, TMDB, AlloCiné showtimes, releases,
    reviews). `ok` is false when one is broken; `alert` then explains which, in French."""
    from hermes_cinema.health import smoke

    with _catalog() as catalog:
        return smoke(catalog.conn)


def main() -> None:
    server.run("stdio")
