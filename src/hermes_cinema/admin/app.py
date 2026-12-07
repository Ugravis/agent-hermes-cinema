"""Admin web UI: FastAPI + Jinja2 + HTMX, behind HTTP basic auth."""

import tempfile
import zipfile
from pathlib import Path

from fastapi import Depends, FastAPI, Request, UploadFile
from fastapi.staticfiles import StaticFiles

from hermes_cinema.admin import browse, films, sources
from hermes_cinema.admin.deps import HERE, Conn, render, require_auth
from hermes_cinema.config import settings  # noqa: F401  (patched in tests)
from hermes_cinema.sources.letterboxd_csv import import_export

app = FastAPI(title="Hermes Cinema admin", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
app.include_router(browse.router)
app.include_router(sources.router)
app.include_router(films.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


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
    return render(request, "dashboard.html", stats=stats, runs=runs, nav="dashboard")


MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@app.get("/import", dependencies=[Depends(require_auth)])
def import_form(request: Request):
    return render(request, "import.html", nav="import")


@app.post("/import", dependencies=[Depends(require_auth)])
async def import_upload(request: Request, conn: Conn, file: UploadFile):
    error, report = None, None
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if not (file.filename or "").lower().endswith(".zip"):
        error = "Le fichier doit être l'export Letterboxd au format .zip."
    elif len(data) > MAX_UPLOAD_BYTES:
        error = "Fichier trop volumineux (20 Mo max)."
    else:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.zip"
            path.write_bytes(data)
            try:
                report = import_export(conn, path)
            except zipfile.BadZipFile:
                error = "Archive zip illisible."
    return render(request, "partials/import_result.html", report=report, error=error)
