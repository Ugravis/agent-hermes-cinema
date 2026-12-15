"""« Ce soir »: watchlist films streamable tonight, pre-scored against the user's tastes.

The score is deterministic; the LLM then picks 5 of the top candidates and explains why.
"""

import sqlite3
from statistics import mean

from hermes_cinema import taste
from hermes_cinema.catalog import Catalog

# Weights of the pre-score components, all on a 0-5 scale.
WEIGHTS = {"genres": 0.4, "directors": 0.3, "tmdb": 0.3}
NEUTRAL = 3.0  # fallback when the user has no ratings yet


def score(film: dict, aff: dict) -> dict:
    """Pre-score breakdown of a film: genre and director affinity, TMDB rating out of 5."""
    base = aff["average"] or NEUTRAL
    genres = [aff["genres"].get(g, base) for g in film["genres"]]
    directors = [aff["directors"][d] for d in film["directors"] if d in aff["directors"]]
    parts = {
        "genres": mean(genres) if genres else base,
        # Best known director: one favourite is a strong signal, unknown ones are neutral.
        "directors": max(directors) if directors else base,
        "tmdb": film["tmdb_rating"] / 2 if film.get("tmdb_rating") else base,
    }
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(total, 2), **{k: round(v, 2) for k, v in parts.items()}}


def _overview(conn: sqlite3.Connection, tmdb_id: int, max_len: int = 400) -> str | None:
    row = conn.execute("SELECT overview FROM films WHERE tmdb_id = ?", (tmdb_id,)).fetchone()
    text = row["overview"] if row else None
    return text if not text or len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def candidates(conn: sqlite3.Connection, catalog: Catalog, limit: int = 15) -> dict:
    """Top watchlist films available tonight on the user's platforms, best score first."""
    watchlist = [f for f in taste.watchlist(conn) if f["tmdb_id"]]
    by_id = {f["tmdb_id"]: f for f in watchlist}
    available = catalog.streaming(by_id)
    aff = taste.affinities(conn)
    known_genres = sorted(aff["genres"], key=aff["genres"].get, reverse=True)[:5]
    ranked = []
    for offer in available:
        film = by_id[offer["tmdb_id"]]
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
                "platforms": offer["platforms"],
                "link": offer["link"],
                "pre_score": detail,
                "matching_favourite_genres": [g for g in film["genres"] if g in known_genres],
                "known_directors": {
                    d: aff["directors"][d] for d in film["directors"] if d in aff["directors"]
                },
            }
        )
    ranked.sort(key=lambda f: -f["pre_score"]["score"])
    return {
        "watchlist_size": len(watchlist),
        "available": len(ranked),
        "candidates": ranked[:limit],
    }
