"""Read-only database browser."""

from dataclasses import dataclass

from fastapi import APIRouter, Depends, Request

from hermes_cinema.admin.deps import Conn, render, require_auth

router = APIRouter(dependencies=[Depends(require_auth)])
PAGE_SIZE = 50
TITLE = "coalesce(f.title_fr, f.lb_title)"
LINK_COLS = "f.id AS film_id, f.lb_uri, f.tmdb_id AS link_tmdb_id, "
FILM_SEARCH = ("f.lb_title", "f.title_fr", "f.original_title", "f.directors")


@dataclass(frozen=True)
class Tab:
    label: str
    columns: tuple[tuple[str, str, str], ...]  # (header, field, kind)
    select: str
    source: str
    order: str
    search: tuple[str, ...]


TABS = {
    "watched": Tab(
        "Vus",
        (
            ("", "poster_path", "poster"),
            ("Titre", "title", "title"),
            ("Année", "year", "num"),
            ("Réalisation", "directors", "list"),
            ("Genres", "genres", "list"),
            ("Note", "rating", "rating"),
            ("♥", "liked", "bool"),
        ),
        LINK_COLS + f"f.poster_path, {TITLE} AS title, f.lb_year AS year, f.directors, "
        "f.genres, u.rating, u.liked",
        "films f JOIN user_films u ON u.film_id = f.id WHERE u.watched = 1",
        "u.rating IS NULL, u.rating DESC, title",
        FILM_SEARCH,
    ),
    "diary": Tab(
        "Journal",
        (
            ("Vu le", "watched_on", "date"),
            ("Titre", "title", "title"),
            ("Note", "rating", "rating"),
            ("Revu", "rewatch", "bool"),
            ("♥", "liked", "bool"),
            ("Critique", "review", "excerpt"),
            ("Tags", "tags", "text"),
            ("Source", "source", "text"),
        ),
        LINK_COLS
        + f"d.watched_on, {TITLE} AS title, d.rating, d.rewatch, d.liked, d.review, d.tags, "
        "d.source",
        "diary_entries d JOIN films f ON f.id = d.film_id WHERE 1",
        "d.watched_on DESC",
        (*FILM_SEARCH, "d.review", "d.tags"),
    ),
    "watchlist": Tab(
        "Watchlist",
        (
            ("", "poster_path", "poster"),
            ("Titre", "title", "title"),
            ("Année", "year", "num"),
            ("Réalisation", "directors", "list"),
            ("Genres", "genres", "list"),
            ("TMDB", "tmdb_rating", "num"),
            ("Ajouté le", "added_on", "date"),
        ),
        LINK_COLS + f"f.poster_path, {TITLE} AS title, f.lb_year AS year, f.directors, "
        "f.genres, round(f.tmdb_rating, 1) AS tmdb_rating, w.added_on",
        "watchlist w JOIN films f ON f.id = w.film_id WHERE 1",
        "w.added_on DESC, title",
        FILM_SEARCH,
    ),
    "films": Tab(
        "Films",
        (
            ("Titre Letterboxd", "lb_title", "title"),
            ("Année", "lb_year", "num"),
            ("Titre FR", "title_fr", "text"),
            ("TMDB id", "tmdb_id", "num"),
            ("Enrichi le", "enriched_at", "date"),
        ),
        LINK_COLS + "f.lb_title, f.lb_year, f.title_fr, f.tmdb_id, f.enriched_at",
        "films f WHERE 1",
        "f.tmdb_id IS NOT NULL, f.lb_title",
        FILM_SEARCH,
    ),
    "cache": Tab(
        "Cache",
        (
            ("Clé", "key", "text"),
            ("Récupéré le", "fetched_at", "date"),
            ("Expire le", "expires_at", "date"),
        ),
        "c.key, c.fetched_at, c.expires_at",
        "cache c WHERE 1",
        "c.fetched_at DESC",
        ("c.key",),
    ),
}


@router.get("/browse")
def browse(request: Request, conn: Conn, tab: str = "watched", q: str = "", page: int = 1):
    tab = tab if tab in TABS else "watched"
    spec, page = TABS[tab], max(page, 1)
    where, params = "", []
    if q.strip():
        where = " AND (" + " OR ".join(f"{col} LIKE ?" for col in spec.search) + ")"
        params = [f"%{q.strip()}%"] * len(spec.search)
    total = conn.execute(f"SELECT count(*) FROM {spec.source}{where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT {spec.select} FROM {spec.source}{where} ORDER BY {spec.order} LIMIT ? OFFSET ?",
        [*params, PAGE_SIZE, (page - 1) * PAGE_SIZE],
    ).fetchall()
    counts = {
        key: conn.execute(f"SELECT count(*) FROM {t.source}").fetchone()[0]
        for key, t in TABS.items()
    }
    context = {
        "counts": counts,
        "tabs": TABS,
        "tab": tab,
        "spec": spec,
        "q": q,
        "page": page,
        "rows": rows,
        "total": total,
        "pages": max(1, -(-total // PAGE_SIZE)),
        "nav": "browse",
    }
    partial = request.headers.get("HX-Request") and request.headers.get("HX-Target") == "table"
    name = "partials/browse_table.html" if partial else "browse.html"
    return render(request, name, **context)
