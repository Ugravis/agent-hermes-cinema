"""Wednesday releases: the week's new films in French theaters, scored against the user's
tastes, with showtimes at the local cinema."""

import sqlite3
from datetime import date, timedelta

from hermes_cinema import taste
from hermes_cinema.catalog import Catalog, truncate
from hermes_cinema.links import allocine_url
from hermes_cinema.scoring import prescore, tmdb_genres
from hermes_cinema.sources.allocine import normalize_title


def release_wednesday(today: date) -> date:
    """Wednesday starting the French release week (Wednesday to Tuesday) containing `today`."""
    return today - timedelta(days=(today.weekday() - 2) % 7)


def _watchlist_titles(conn: sqlite3.Connection) -> dict[str, int | None]:
    """Normalized titles (French, Letterboxd, original) of watchlist films -> year."""
    titles: dict[str, int | None] = {}
    rows = conn.execute(
        "SELECT f.title_fr, f.lb_title, f.original_title, f.lb_year "
        "FROM watchlist w JOIN films f ON f.id = w.film_id"
    )
    for row in rows:
        for t in (row["title_fr"], row["lb_title"], row["original_title"]):
            if t:
                titles[normalize_title(t)] = row["lb_year"]
    return titles


def week_releases(
    conn: sqlite3.Connection,
    catalog: Catalog,
    today: date | None = None,
    showtime_days: int = 3,
    limit: int = 10,
) -> dict:
    """New films of the release week, best pre-score first, with local showtimes.

    Showtimes cover `showtime_days` days from today (or from the Wednesday if later).
    Films with an older release date are re-releases, listed apart. Output is trimmed for
    the LLM: `limit` releases, 3 re-releases, short synopsis, at most 6 times a day.
    """
    today = today or date.today()
    wednesday = release_wednesday(today)
    week_end = wednesday + timedelta(days=6)
    aff = taste.affinities(conn)
    watchlist = _watchlist_titles(conn)

    showtimes: dict[int, dict[str, list[str]]] = {}
    first_day = max(today, wednesday)
    if catalog.theater_id:
        for offset in range(max(0, showtime_days)):
            day = first_day + timedelta(days=offset)
            for film in catalog.showtimes(day):
                times = [" ".join([t["time"], t["version"]]) for t in film["showtimes"]][-6:]
                if times:
                    showtimes.setdefault(film["allocine_id"], {})[day.isoformat()] = times

    new, rereleases = [], []
    for film in catalog.week_releases(wednesday):
        genres = tmdb_genres(film["genres"])
        rating = film["press_rating"] or film["user_rating"]
        released = film["release_date"]
        year = int(released[:4]) if released else None
        key = normalize_title(film["title"])
        in_watchlist = key in watchlist and (
            year is None or watchlist[key] is None or abs(watchlist[key] - year) <= 1
        )
        entry = {k: v for k, v in film.items() if k != "cast"} | {
            "url": allocine_url(film["allocine_id"]),
            "synopsis": truncate(film["synopsis"], 200),
            "pre_score": prescore(genres, film["directors"], rating, aff),
            "matching_favourite_genres": [g for g in genres if aff["genres"].get(g, 0) >= 3.8],
            "known_directors": {
                d: aff["directors"][d] for d in film["directors"] if d in aff["directors"]
            },
            "in_watchlist": in_watchlist,
            "local_showtimes": showtimes.get(film["allocine_id"], {}),
        }
        if released and wednesday.isoformat() <= released <= week_end.isoformat():
            new.append(entry)
        else:
            rereleases.append(entry)

    def order(f: dict) -> tuple:
        return (not f["in_watchlist"], -f["pre_score"]["score"])

    return {
        "week": {"from": wednesday.isoformat(), "to": week_end.isoformat()},
        "showtimes_from": first_day.isoformat() if catalog.theater_id else None,
        "total_releases": len(new),
        "releases": sorted(new, key=order)[:limit],
        "rereleases": sorted(rereleases, key=order)[:3],
    }
