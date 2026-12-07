import sqlite3

import pytest

from hermes_cinema import db


def test_schema_created(conn):
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"films", "diary_entries", "user_films", "watchlist", "cache", "source_runs"} <= tables


def test_migrate_is_idempotent(conn):
    assert db.migrate(conn) == []


def test_film_identity_unique(conn):
    conn.execute("INSERT INTO films (lb_title, lb_year) VALUES ('Alien', 1979)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO films (lb_title, lb_year) VALUES ('Alien', 1979)")


def test_track_run_ok(conn):
    with db.track_run(conn, "rss") as run:
        run["items"] = 3
    row = conn.execute("SELECT status, items, finished_at FROM source_runs").fetchone()
    assert (row["status"], row["items"]) == ("ok", 3)
    assert row["finished_at"]


def test_track_run_error(conn):
    with pytest.raises(RuntimeError), db.track_run(conn, "rss"):
        raise RuntimeError("boom")
    row = conn.execute("SELECT status, error FROM source_runs").fetchone()
    assert row["status"] == "error"
    assert "boom" in row["error"]
