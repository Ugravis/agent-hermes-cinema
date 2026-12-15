"""MCP server `cinema-catalog`: external film data (TMDB, AlloCiné) for Hermes (stdio)."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from mcp.server.mcpserver import MCPServer

from hermes_cinema import db, film, releases, tonight
from hermes_cinema.catalog import JUSTWATCH_ATTRIBUTION, Catalog
from hermes_cinema.config import settings
from hermes_cinema.links import allocine_url

server = MCPServer(
    "cinema-catalog",
    instructions=(
        "External film data for France: TMDB film sheets, "
        "local cinema showtimes, weekly releases and reviews (AlloCiné) and "
        "tonight's watchlist picks. "
        "Link every film you mention to its `url`."
        + (
            " When showing streaming platforms to the user, credit JustWatch."
            if settings.streaming_enabled
            else " Streaming availability is disabled: never mention platforms."
        )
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
def film_sheet(title: str, year: int | None = None, tmdb_id: int | None = None) -> dict:
    """Everything about one film found by title (French or original): TMDB sheet, poster and page
    URLs, the user's history with it (`personal`: rating, like, watchlist, viewings and own
    reviews), and a pre-score against their tastes (out of 5).

    Give the year when the user does. `alternatives` lists other films matching the title: call
    again with their `tmdb_id` if the user meant one of them. `found` is false without a match.
    """
    with _catalog() as catalog:
        return film.sheet(catalog.conn, catalog, title, year, tmdb_id)


def streaming_candidates(tmdb_ids: list[int]) -> dict:
    """Which of these films can be watched now in France on the user's streaming subscriptions
    (subscription, free or with ads; rentals excluded). Returns platforms and a watch link."""
    with _catalog() as catalog:
        films = catalog.streaming(tmdb_ids[:200])
    return {"count": len(films), "films": films, "attribution": JUSTWATCH_ATTRIBUTION}


if settings.streaming_enabled:
    server.tool()(streaming_candidates)


@server.tool()
def tonight_candidates(limit: int = 15) -> dict:
    """« Ce soir »: films from the user's watchlist ranked by a deterministic pre-score (genre and
    director affinity from their ratings, TMDB rating). Each candidate has a synopsis, score
    breakdown and the favourite genres or known directors it matches. Pick the best 5 from these.
    When `streaming` is true, only films on the user's subscriptions are listed, with their
    `platforms` and `watch_url`; when false, availability is unknown."""
    with _catalog() as catalog:
        result = tonight.candidates(catalog.conn, catalog, limit=max(1, min(limit, 30)))
    return result | ({"attribution": JUSTWATCH_ATTRIBUTION} if result["streaming"] else {})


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
        "films": [
            f
            | {
                "url": allocine_url(f["allocine_id"]),
                "showtimes": compact_showtimes(f["showtimes"]),
            }
            for f in films
        ],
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
