"""Admin web UI: FastAPI + Jinja2 + HTMX, behind HTTP basic auth."""

import secrets
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from hermes_cinema import db
from hermes_cinema.config import settings

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")
security = HTTPBasic(realm="hermes-cinema")


def require_auth(credentials: Annotated[HTTPBasicCredentials, Depends(security)]) -> str:
    if not settings.admin_password:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "ADMIN_PASSWORD is not set")
    user_ok = secrets.compare_digest(credentials.username.encode(), settings.admin_user.encode())
    pass_ok = secrets.compare_digest(
        credentials.password.encode(), settings.admin_password.encode()
    )
    if not (user_ok and pass_ok):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid credentials",
            headers={"WWW-Authenticate": 'Basic realm="hermes-cinema"'},
        )
    return credentials.username


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.connect(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]

app = FastAPI(title="Hermes Cinema admin", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def render(request: Request, name: str, **context):
    return templates.TemplateResponse(request, name, context)


STATS = {
    "films": "SELECT count(*) FROM films",
    "watched": "SELECT count(*) FROM user_films WHERE watched = 1",
    "diary": "SELECT count(*) FROM diary_entries",
    "rated": "SELECT count(*) FROM user_films WHERE rating IS NOT NULL",
    "watchlist": "SELECT count(*) FROM watchlist",
    "no_tmdb": "SELECT count(*) FROM films WHERE tmdb_id IS NULL",
}


@app.get("/", dependencies=[Depends(require_auth)])
def dashboard(request: Request, conn: Conn):
    stats = {key: conn.execute(sql).fetchone()[0] for key, sql in STATS.items()}
    runs = conn.execute(
        "SELECT source, status, started_at, items, error FROM source_runs "
        "WHERE id IN (SELECT max(id) FROM source_runs GROUP BY source) ORDER BY source"
    ).fetchall()
    return render(request, "dashboard.html", stats=stats, runs=runs, page="dashboard")
