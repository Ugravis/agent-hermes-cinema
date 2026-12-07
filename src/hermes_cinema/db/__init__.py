"""SQLite access: connection, migrations, run tracking."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

from hermes_cinema.config import settings


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open the database and apply pending migrations."""
    path = Path(path or settings.db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    # One connection per request in the admin UI, but FastAPI may hop threads within it.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply `migrations/NNN_*.sql` files not yet recorded. Returns applied names."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    files = sorted(
        (f for f in resources.files(__package__).joinpath("migrations").iterdir()),
        key=lambda f: f.name,
    )
    applied = []
    for f in files:
        if not f.name.endswith(".sql") or f.name in done:
            continue
        with conn:
            conn.executescript(f.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (?)", (f.name,))
        applied.append(f.name)
    return applied


@contextmanager
def track_run(conn: sqlite3.Connection, source: str) -> Iterator[dict]:
    """Record a source refresh in `source_runs`. Set `run["items"]` inside the block."""
    with conn:
        run_id = conn.execute("INSERT INTO source_runs (source) VALUES (?)", (source,)).lastrowid
    run = {"id": run_id, "items": 0}
    try:
        yield run
    except Exception as exc:
        with conn:
            conn.execute(
                "UPDATE source_runs SET status='error', finished_at=datetime('now'), "
                "items=?, error=? WHERE id=?",
                (run["items"], f"{type(exc).__name__}: {exc}", run_id),
            )
        raise
    with conn:
        conn.execute(
            "UPDATE source_runs SET status='ok', finished_at=datetime('now'), items=? WHERE id=?",
            (run["items"], run_id),
        )
