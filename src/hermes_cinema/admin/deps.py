"""Shared admin dependencies: auth, DB connection, templates."""

import json
import secrets
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from hermes_cinema import db
from hermes_cinema.config import settings

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.filters["json_list"] = lambda value: ", ".join(json.loads(value or "[]"))
security = HTTPBasic(realm="hermes-cinema")


def film_links(lb_uri: str | None, tmdb_id: int | None) -> list[tuple[str, str]]:
    """External pages for a film, when we can build them."""
    links = []
    if lb_uri:
        links.append(("Letterboxd", lb_uri))
    elif tmdb_id:
        # Letterboxd redirects /tmdb/<id>/ to the film page.
        links.append(("Letterboxd", f"https://letterboxd.com/tmdb/{tmdb_id}/"))
    if tmdb_id:
        links.append(("TMDB", f"https://www.themoviedb.org/movie/{tmdb_id}"))
    return links


templates.env.globals["film_links"] = film_links


def asset(path: str) -> str:
    """Static URL with a version so browsers reload a file when it changes."""
    version = int((HERE / "static" / path).stat().st_mtime)
    return f"/static/{path}?v={version}"


templates.env.globals["asset"] = asset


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


def render(request: Request, name: str, **context):
    return templates.TemplateResponse(request, name, context)
