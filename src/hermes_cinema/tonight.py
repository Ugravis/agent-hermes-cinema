"""« Ce soir »: watchlist films pre-scored against the user's tastes.

Only films streamable tonight are kept when STREAMING_ENABLED is on.

The score is deterministic; the LLM then picks 5 of the top candidates and explains why.
"""

import sqlite3

from hermes_cinema import taste
from hermes_cinema.catalog import Catalog
from hermes_cinema.config import settings
from hermes_cinema.scoring import prescore


def score(film: dict, aff: dict) -> dict:
    """Pre-score of a watchlist film; the critics component is the TMDB rating out of 5."""
    rating = film["tmdb_rating"] / 2 if film.get("tmdb_rating") else None
    return prescore(film["genres"], film["directors"], rating, aff)


def _overview(conn: sqlite3.Connection, tmdb_id: int, max_len: int = 400) -> str | None:
    row = conn.execute("SELECT overview FROM films WHERE tmdb_id = ?", (tmdb_id,)).fetchone()
    text = row["overview"] if row else None
    return text if not text or len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def candidates(
    conn: sqlite3.Connection, catalog: Catalog, limit: int = 15, streaming: bool | None = None
) -> dict:
    """Top watchlist films, best score first; `streaming` defaults to STREAMING_ENABLED."""
    streaming = settings.streaming_enabled if streaming is None else streaming
    watchlist = [f for f in taste.watchlist(conn) if f["tmdb_id"]]
    by_id = {f["tmdb_id"]: f for f in watchlist}
    offers = {o["tmdb_id"]: o for o in catalog.streaming(by_id)} if streaming else {}
    available = offers if streaming else by_id
    aff = taste.affinities(conn)
    known_genres = sorted(aff["genres"], key=aff["genres"].get, reverse=True)[:5]
    ranked = []
    for tmdb_id in available:
        film = by_id[tmdb_id]
        detail = score(film, aff)
        ranked.append(
            {
                "tmdb_id": film["tmdb_id"],
                "title": film["title_fr"] or film["title"],
                "original_title": film["title"],
                "year": film["year"],
                "genres": film["genres"],
                "directors": film["directors"],
                "runtime": film["runtime"],
                "tmdb_rating": film["tmdb_rating"],
                "overview": _overview(conn, film["tmdb_id"]),
                "added_to_watchlist": film["added_on"],
                "url": film["url"],
                "pre_score": detail,
                "matching_favourite_genres": [g for g in film["genres"] if g in known_genres],
                "known_directors": {
                    d: aff["directors"][d] for d in film["directors"] if d in aff["directors"]
                },
            }
        )
        if streaming:
            offer = offers[tmdb_id]
            ranked[-1] |= {"platforms": offer["platforms"], "watch_url": offer["link"]}
    ranked.sort(key=lambda f: -f["pre_score"]["score"])
    return {
        "streaming": streaming,
        "watchlist_size": len(watchlist),
        "available": len(ranked),
        "candidates": ranked[:limit],
    }
