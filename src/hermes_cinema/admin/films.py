"""Film detail page."""

from fastapi import APIRouter, Depends, HTTPException, Request

from hermes_cinema.admin.deps import Conn, render, require_auth

router = APIRouter(dependencies=[Depends(require_auth)])


@router.get("/films/{film_id}")
def film_page(request: Request, conn: Conn, film_id: int):
    film = conn.execute("SELECT * FROM films WHERE id = ?", (film_id,)).fetchone()
    if film is None:
        raise HTTPException(404, "Film not found")
    state = conn.execute("SELECT * FROM user_films WHERE film_id = ?", (film_id,)).fetchone()
    watchlist = conn.execute(
        "SELECT added_on FROM watchlist WHERE film_id = ?", (film_id,)
    ).fetchone()
    diary = conn.execute(
        "SELECT * FROM diary_entries WHERE film_id = ? ORDER BY watched_on DESC", (film_id,)
    ).fetchall()
    return render(
        request,
        "film.html",
        film=film,
        title=film["title_fr"] or film["lb_title"],
        state=state,
        watchlist=watchlist,
        diary=diary,
        nav="browse",
    )
