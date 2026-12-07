"""Film and diary upserts shared by the Letterboxd importers."""

import sqlite3


def upsert_film(
    conn: sqlite3.Connection,
    title: str,
    year: int | None,
    *,
    lb_uri: str | None = None,
    tmdb_id: int | None = None,
) -> int:
    """Return the film id, creating the film if needed. Matches on tmdb_id, then (title, year)."""
    row = None
    if tmdb_id is not None:
        row = conn.execute("SELECT id FROM films WHERE tmdb_id = ?", (tmdb_id,)).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT id FROM films WHERE lb_title = ? AND lb_year IS ?", (title, year)
        ).fetchone()
    if row is None:
        return conn.execute(
            "INSERT INTO films (lb_title, lb_year, lb_uri, tmdb_id) VALUES (?, ?, ?, ?)",
            (title, year, lb_uri, tmdb_id),
        ).lastrowid
    conn.execute(
        "UPDATE films SET lb_uri = coalesce(lb_uri, ?), tmdb_id = coalesce(tmdb_id, ?) "
        "WHERE id = ?",
        (lb_uri, tmdb_id, row["id"]),
    )
    return row["id"]


def upsert_diary_entry(
    conn: sqlite3.Connection,
    film_id: int,
    watched_on: str,
    *,
    source: str,
    logged_on: str | None = None,
    rating: float | None = None,
    rewatch: bool = False,
    liked: bool | None = None,
    review: str | None = None,
    tags: str | None = None,
) -> None:
    """Insert or update a viewing. Existing review/tags/like are kept when not provided."""
    conn.execute(
        """
        INSERT INTO diary_entries
            (film_id, watched_on, logged_on, rating, rewatch, liked, review, tags, source)
        VALUES (?, ?, ?, ?, ?, coalesce(?, 0), ?, ?, ?)
        ON CONFLICT (film_id, watched_on) DO UPDATE SET
            logged_on = coalesce(excluded.logged_on, logged_on),
            rating    = excluded.rating,
            rewatch   = excluded.rewatch,
            liked     = coalesce(?, liked),
            review    = coalesce(excluded.review, review),
            tags      = coalesce(excluded.tags, tags)
        """,
        (film_id, watched_on, logged_on, rating, int(rewatch), liked, review, tags, source, liked),
    )


def upsert_user_film(conn: sqlite3.Connection, film_id: int, **fields) -> None:
    """Set some of watched / rating / liked / rated_on on the film's user state."""
    conn.execute("INSERT OR IGNORE INTO user_films (film_id) VALUES (?)", (film_id,))
    if fields:
        assignments = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(
            f"UPDATE user_films SET {assignments} WHERE film_id = ?", (*fields.values(), film_id)
        )
