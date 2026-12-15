"""Source status and manual refresh."""

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Request

from hermes_cinema import health
from hermes_cinema.admin.deps import Conn, render, require_auth
from hermes_cinema.sources import letterboxd_rss, tmdb

router = APIRouter(dependencies=[Depends(require_auth)])


@dataclass(frozen=True)
class Source:
    label: str
    description: str
    refresh: Callable | None = None  # (conn) -> summary str


def _refresh_rss(conn) -> str:
    return f"{letterboxd_rss.refresh(conn)} entrées lues"


def _refresh_tmdb(conn) -> str:
    report = tmdb.enrich(conn)
    return (
        f"{report.resolved} résolus, {report.enriched} enrichis, "
        f"{len(report.unresolved)} introuvables"
    )


def _smoke(conn) -> str:
    result = health.smoke(conn)
    if not result["ok"]:
        raise RuntimeError(result["alert"])
    return f"{len(result['checks'])} sources OK"


SOURCES = {
    "letterboxd_csv": Source("Letterboxd (export CSV)", "Historique complet, import manuel."),
    "letterboxd_rss": Source(
        "Letterboxd (RSS)", "~50 derniers visionnages et notes.", _refresh_rss
    ),
    "tmdb": Source(
        "TMDB", "Résolution des ids TMDB, genres, réalisateurs, résumés.", _refresh_tmdb
    ),
    "smoke": Source(
        "Test des sources",
        "Vérifie en direct Letterboxd, TMDB et AlloCiné (séances, sorties, critiques).",
        _smoke,
    ),
}


def _context(conn, **extra) -> dict:
    last = {
        row["source"]: row
        for row in conn.execute(
            "SELECT * FROM source_runs WHERE id IN "
            "(SELECT max(id) FROM source_runs GROUP BY source)"
        )
    }
    history = conn.execute("SELECT * FROM source_runs ORDER BY id DESC LIMIT 20").fetchall()
    return {"sources": SOURCES, "last": last, "history": history, "nav": "sources", **extra}


@router.get("/sources")
def sources_page(request: Request, conn: Conn):
    return render(request, "sources.html", **_context(conn))


@router.post("/sources/{name}/refresh")
def refresh_source(request: Request, conn: Conn, name: str):
    source = SOURCES.get(name)
    if source is None or source.refresh is None:
        raise HTTPException(404, "Unknown source")
    try:
        message, ok = source.refresh(conn), True
    except Exception as exc:  # recorded in source_runs by track_run when raised inside it
        message, ok = f"{type(exc).__name__}: {exc}", False
    flash = {"source": name, "ok": ok, "message": message}
    return render(request, "partials/sources_panel.html", **_context(conn, flash=flash))
