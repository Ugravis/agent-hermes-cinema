"""Sheet of one film found by title: TMDB data plus the user's own history with it."""

import sqlite3

from hermes_cinema import taste, tonight
from hermes_cinema.catalog import Catalog
from hermes_cinema.sources.allocine import normalize_title

MAX_ALTERNATIVES = 4


def _best_first(
    conn: sqlite3.Connection, results: list[dict], title: str, year: int | None
) -> list[dict]:
    """Exact title first, then year within one, then films already known, then TMDB order."""
    wanted = normalize_title(title)
    known = {r[0] for r in conn.execute("SELECT tmdb_id FROM films WHERE tmdb_id IS NOT NULL")}

    def rank(r: dict) -> tuple[bool, bool, bool]:
        titles = {normalize_title(t) for t in (r["title"], r["original_title"]) if t}
        near = year is None or (r["year"] is not None and abs(r["year"] - year) <= 1)
        return (wanted not in titles, not near, r["tmdb_id"] not in known)

    return sorted(results, key=rank)


def personal(conn: sqlite3.Connection, tmdb_id: int) -> dict:
    """The user's history with a film: rating, like, watchlist, viewings and written reviews."""
    row = conn.execute(
        """
        SELECT f.id, u.watched, u.rating, u.liked, w.film_id IS NOT NULL AS in_watchlist
        FROM films f
        LEFT JOIN user_films u ON u.film_id = f.id
        LEFT JOIN watchlist w ON w.film_id = f.id
        WHERE f.tmdb_id = ?
        """,
        (tmdb_id,),
    ).fetchone()
    viewings = (
        conn.execute(
            "SELECT watched_on, rating, rewatch, review FROM diary_entries "
            "WHERE film_id = ? ORDER BY watched_on DESC",
            (row["id"],),
        ).fetchall()
        if row
        else []
    )
    return {
        "watched": bool(row and row["watched"]),
        "rating": row["rating"] if row else None,
        "liked": bool(row and row["liked"]),
        "in_watchlist": bool(row and row["in_watchlist"]),
        "viewings": [dict(v) | {"rewatch": bool(v["rewatch"])} for v in viewings],
    }


def sheet(
    conn: sqlite3.Connection,
    catalog: Catalog,
    title: str,
    year: int | None = None,
    tmdb_id: int | None = None,
) -> dict:
    """Film sheet with the user's history, a pre-score, and other films matching the title."""
    alternatives: list[dict] = []
    if tmdb_id is None:
        results = _best_first(conn, catalog.search(title, year), title, year)
        if not results:
            return {"found": False, "query": title}
        tmdb_id = results[0]["tmdb_id"]
        alternatives = results[1 : MAX_ALTERNATIVES + 1]
    details = catalog.movie_details(tmdb_id)
    aff = taste.affinities(conn)
    return {
        "found": True,
        **details,
        "personal": personal(conn, tmdb_id),
        "pre_score": tonight.score(details, aff),
        "known_directors": {
            d: aff["directors"][d] for d in details["directors"] if d in aff["directors"]
        },
        "alternatives": alternatives,
    }
