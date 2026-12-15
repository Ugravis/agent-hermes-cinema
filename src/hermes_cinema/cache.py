"""JSON cache with expiry in the `cache` table, for external data (TMDB, AlloCiné)."""

import json
import sqlite3
from collections.abc import Callable
from typing import Any

DEFAULT_TTL_HOURS = 24


def get(conn: sqlite3.Connection, key: str) -> Any | None:
    """Cached value, or None when missing or expired."""
    row = conn.execute(
        "SELECT value FROM cache WHERE key = ? AND expires_at > datetime('now')", (key,)
    ).fetchone()
    return json.loads(row["value"]) if row else None


def put(conn: sqlite3.Connection, key: str, value: Any, ttl_hours: float = DEFAULT_TTL_HOURS):
    with conn:
        conn.execute(
            """
            INSERT INTO cache (key, value, fetched_at, expires_at)
            VALUES (?, ?, datetime('now'), datetime('now', ?))
            ON CONFLICT (key) DO UPDATE SET
                value = excluded.value, fetched_at = excluded.fetched_at,
                expires_at = excluded.expires_at
            """,
            (key, json.dumps(value, ensure_ascii=False), f"{ttl_hours * 3600:+.0f} seconds"),
        )


def cached(
    conn: sqlite3.Connection,
    key: str,
    fetch: Callable[[], Any],
    ttl_hours: float = DEFAULT_TTL_HOURS,
) -> Any:
    """Return the cached value for `key`, calling `fetch` and storing its result on a miss."""
    value = get(conn, key)
    if value is None:
        value = fetch()
        put(conn, key, value, ttl_hours)
    return value


def purge_expired(conn: sqlite3.Connection) -> int:
    with conn:
        return conn.execute("DELETE FROM cache WHERE expires_at <= datetime('now')").rowcount
