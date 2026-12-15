"""MCP server `cinema-catalog`: external film data (TMDB, AlloCiné) for Hermes (stdio)."""

from collections.abc import Iterator
from contextlib import contextmanager

from mcp.server.mcpserver import MCPServer

from hermes_cinema import db, tonight
from hermes_cinema.catalog import JUSTWATCH_ATTRIBUTION, Catalog

server = MCPServer(
    "cinema-catalog",
    instructions=(
        "External film data for France: TMDB film sheets, streaming availability and "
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


def main() -> None:
    server.run("stdio")
