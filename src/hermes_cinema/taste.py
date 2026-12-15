"""Deterministic queries on personal Letterboxd data: diary, watchlist, stats, taste profile."""

import json
import re
import sqlite3
from datetime import date, timedelta

from hermes_cinema.links import film_url

# Bayesian shrinkage: a genre/director needs this many ratings to move away from the global mean.
GENRE_PRIOR = 5
DIRECTOR_PRIOR = 2
# Keep tool outputs small: they go into the LLM context.
MAX_OWN_REVIEW_CHARS = 600

_FILM_COLUMNS = """
    f.tmdb_id, f.lb_uri, f.lb_title AS title, f.title_fr, f.lb_year AS year,
    f.genres, f.directors, f.runtime, f.tmdb_rating
"""


def period_bounds(period: str, today: date | None = None) -> tuple[str | None, str | None]:
    """Inclusive ISO date bounds of a named period.

    Accepts this_week, last_week, this_month, last_month, this_year, last_year, all,
    a year (`2026`) or a month (`2026-03`). Weeks start on Monday.
    """
    today = today or date.today()
    if period == "all":
        return None, None
    if period == "this_week":
        return (today - timedelta(days=today.weekday())).isoformat(), today.isoformat()
    if period == "last_week":
        end = today - timedelta(days=today.weekday() + 1)
        return (end - timedelta(days=6)).isoformat(), end.isoformat()
    if period == "this_month":
        return today.replace(day=1).isoformat(), today.isoformat()
    if period == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1).isoformat(), end.isoformat()
    if period == "this_year":
        return today.replace(month=1, day=1).isoformat(), today.isoformat()
    if period == "last_year":
        return f"{today.year - 1}-01-01", f"{today.year - 1}-12-31"
    if re.fullmatch(r"\d{4}", period):
        return f"{period}-01-01", f"{period}-12-31"
    if m := re.fullmatch(r"(\d{4})-(\d{2})", period):
        year, month = int(m[1]), int(m[2])
        start = date(year, month, 1)
        end = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
        return start.isoformat(), end.isoformat()
    raise ValueError(f"unknown period: {period!r}")


def _film(row: sqlite3.Row) -> dict:
    film = dict(row)
    film["genres"] = json.loads(film["genres"])
    film["directors"] = json.loads(film["directors"])
    film["url"] = film_url(film["tmdb_id"], film.pop("lb_uri"))
    return film


def _range_clause(start: str | None, end: str | None) -> tuple[str, list]:
    clauses, params = [], []
    if start:
        clauses.append("d.watched_on >= ?")
        params.append(start)
    if end:
        clauses.append("d.watched_on <= ?")
        params.append(end)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), params


def diary(
    conn: sqlite3.Connection,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 100,
) -> list[dict]:
    """Viewings between two ISO dates (inclusive), most recent first."""
    where, params = _range_clause(date_from, date_to)
    rows = conn.execute(
        f"""
        SELECT d.watched_on, d.rating, d.rewatch, d.liked, d.review, d.tags, {_FILM_COLUMNS}
        FROM diary_entries d JOIN films f ON f.id = d.film_id
        {where}
        ORDER BY d.watched_on DESC, d.id DESC
        LIMIT ?
        """,
        (*params, limit),
    ).fetchall()
    entries = []
    for row in rows:
        entry = _film(row)
        entry["rewatch"] = bool(entry["rewatch"])
        entry["liked"] = bool(entry["liked"])
        entries.append(entry)
    return entries


def stars(rating: float) -> str:
    """4.5 -> ★★★★½"""
    return "★" * int(rating) + ("½" if rating % 1 else "")


def reviews(
    conn: sqlite3.Connection,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 60,
) -> list[dict]:
    """The user's own written reviews, most recent first, with the film and rating."""
    where, params = _range_clause(date_from, date_to)
    rows = conn.execute(
        f"""
        SELECT d.watched_on, d.rating, d.liked, substr(d.review, 1, ?) AS review,
               f.tmdb_id, f.lb_uri, coalesce(f.title_fr, f.lb_title) AS title,
               f.lb_year AS year, f.genres, f.directors
        FROM diary_entries d JOIN films f ON f.id = d.film_id
        {where or " WHERE 1"} AND d.review IS NOT NULL
        ORDER BY d.watched_on DESC, d.id DESC
        LIMIT ?
        """,
        (MAX_OWN_REVIEW_CHARS, *params, limit),
    ).fetchall()
    return [_film(r) | {"liked": bool(r["liked"])} for r in rows]


def watchlist(conn: sqlite3.Connection) -> list[dict]:
    """Films on the watchlist, most recently added first."""
    rows = conn.execute(
        f"""
        SELECT w.added_on, {_FILM_COLUMNS}
        FROM watchlist w JOIN films f ON f.id = w.film_id
        ORDER BY w.added_on DESC, f.lb_title
        """
    ).fetchall()
    return [_film(r) for r in rows]


def _ranked(
    conn: sqlite3.Connection, field: str, source: str, where: str, params: list, prior: int
) -> list[dict]:
    """Count and average rating per genre/director, with a Bayesian score.

    `source` is a subquery exposing `film_id`, `rating`; `field` is `genres` or `directors`.
    """
    global_avg = conn.execute(f"SELECT avg(rating) FROM ({source}) s {where}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT j.value AS name, count(*) AS count, avg(s.rating) AS avg_rating,
               count(s.rating) AS rated
        FROM ({source}) s JOIN films f ON f.id = s.film_id, json_each(f.{field}) j
        {where}
        GROUP BY j.value
        """,
        params,
    ).fetchall()
    ranked = []
    for r in rows:
        item = {"name": r["name"], "count": r["count"], "avg_rating": None, "score": None}
        if r["avg_rating"] is not None:
            item["avg_rating"] = round(r["avg_rating"], 2)
            item["score"] = round(
                (r["rated"] * r["avg_rating"] + prior * global_avg) / (r["rated"] + prior), 2
            )
        ranked.append(item)
    return ranked


def _monthly(months: list[dict]) -> dict:
    """Breakdown by month, with the busiest and the best rated (3 viewings or more) months."""
    enough = [m for m in months if m["viewings"] >= 3 and m["average_rating"] is not None]
    return {
        "by_month": months,
        "busiest_month": max(months, key=lambda m: m["viewings"]),
        "best_rated_month": max(enough, key=lambda m: m["average_rating"], default=None),
    }


def stats(conn: sqlite3.Connection, period: str = "this_month", today: date | None = None) -> dict:
    """Viewing statistics for a period (see `period_bounds`)."""
    start, end = period_bounds(period, today)
    where, params = _range_clause(start, end)
    base = f"FROM diary_entries d JOIN films f ON f.id = d.film_id{where}"
    totals = conn.execute(
        f"""
        SELECT count(*) AS viewings, count(DISTINCT d.film_id) AS films,
               sum(d.rewatch) AS rewatches, count(d.rating) AS rated,
               avg(d.rating) AS average_rating, sum(d.liked) AS liked,
               sum(f.runtime) AS runtime_minutes
        {base}
        """,
        params,
    ).fetchone()
    rated = f"{base}{' AND' if where else ' WHERE'} d.rating IS NOT NULL"
    distribution = {
        str(r["rating"]): r["n"]
        for r in conn.execute(
            f"SELECT d.rating, count(*) AS n {rated} GROUP BY d.rating ORDER BY d.rating", params
        )
    }
    source = "SELECT d.film_id, d.rating, d.watched_on FROM diary_entries d"
    s_where = where.replace("d.watched_on", "s.watched_on")

    def top(field: str, prior: int) -> list[dict]:
        items = _ranked(conn, field, source, s_where, params, prior)
        return sorted(items, key=lambda i: (-i["count"], -(i["avg_rating"] or 0)))[:5]

    def by_rating(order: str, limit: int) -> list[dict]:
        rows = conn.execute(
            f"""
            SELECT d.rating, d.watched_on, d.review, coalesce(f.title_fr, f.lb_title) AS title,
                   f.lb_year AS year, f.tmdb_id, f.lb_uri
            {rated}
            ORDER BY d.rating {order}, d.watched_on DESC LIMIT ?
            """,
            (*params, limit),
        )
        films = [dict(r) for r in rows]
        return [
            f
            | {
                "stars": stars(f["rating"]),
                "review": f["review"] and f["review"][:MAX_OWN_REVIEW_CHARS],
                "url": film_url(f["tmdb_id"], f.pop("lb_uri")),
            }
            for f in films
        ]

    months = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT substr(d.watched_on, 1, 7) AS month, count(*) AS viewings,
                   round(avg(d.rating), 2) AS average_rating
            {base} GROUP BY month ORDER BY month
            """,
            params,
        )
    ]
    avg = totals["average_rating"]
    hours, minutes = divmod(totals["runtime_minutes"] or 0, 60)
    return {
        "period": {"name": period, "from": start, "to": end},
        "viewings": totals["viewings"],
        "films": totals["films"],
        "rewatches": totals["rewatches"] or 0,
        "rated": totals["rated"],
        "average_rating": round(avg, 2) if avg is not None else None,
        "liked": totals["liked"] or 0,
        "runtime_minutes": totals["runtime_minutes"] or 0,
        "runtime": f"{hours} h {minutes:02}",
        "rating_distribution": distribution,
        "rating_stars": " · ".join(
            f"{stars(float(r))} ×{n}" for r, n in reversed(distribution.items())
        ),
        "top_genres": top("genres", GENRE_PRIOR),
        "top_directors": top("directors", DIRECTOR_PRIOR),
        "best_rated": by_rating("DESC", 5),
        "worst_rated": by_rating("ASC", 3),
        # Only useful when the period covers several months (yearly recap).
        **(_monthly(months) if len(months) > 1 else {}),
    }


_PROFILE_SOURCE = "SELECT film_id, rating FROM user_films WHERE watched = 1 OR rating IS NOT NULL"


def affinities(conn: sqlite3.Connection) -> dict:
    """Bayesian score (out of 5) per genre and per director, and the global average rating.

    Used to pre-score unseen films; genres or directors never rated are absent.
    """
    global_avg = conn.execute(f"SELECT avg(rating) FROM ({_PROFILE_SOURCE})").fetchone()[0]

    def scores(field: str, prior: int) -> dict[str, float]:
        items = _ranked(conn, field, _PROFILE_SOURCE, "", [], prior)
        return {i["name"]: i["score"] for i in items if i["score"] is not None}

    return {
        "average": global_avg,
        "genres": scores("genres", GENRE_PRIOR),
        "directors": scores("directors", DIRECTOR_PRIOR),
    }


def taste_profile(conn: sqlite3.Connection) -> dict:
    """All-time tastes from current film ratings: favourite genres, directors and films."""
    source = _PROFILE_SOURCE
    totals = conn.execute(
        f"SELECT count(*) AS films, count(rating) AS rated, avg(rating) AS avg FROM ({source})"
    ).fetchone()
    distribution = {
        str(r["rating"]): r["n"]
        for r in conn.execute(
            f"SELECT rating, count(*) AS n FROM ({source}) WHERE rating IS NOT NULL "
            "GROUP BY rating ORDER BY rating"
        )
    }

    def scored(field: str, prior: int, min_count: int) -> list[dict]:
        items = [
            i
            for i in _ranked(conn, field, source, "", [], prior)
            if i["score"] is not None and i["count"] >= min_count
        ]
        return sorted(items, key=lambda i: (-i["score"], -i["count"]))

    genres = scored("genres", GENRE_PRIOR, 3)
    favourites = conn.execute(
        f"""
        SELECT u.rating, u.liked, {_FILM_COLUMNS}
        FROM user_films u JOIN films f ON f.id = u.film_id
        WHERE u.rating >= 4.5 OR u.liked = 1
        ORDER BY u.rating DESC NULLS LAST, u.liked DESC, f.lb_title
        LIMIT 20
        """
    ).fetchall()
    return {
        "films_watched": totals["films"],
        "films_rated": totals["rated"],
        "average_rating": round(totals["avg"], 2) if totals["avg"] is not None else None,
        "rating_distribution": distribution,
        "favourite_genres": genres[:10],
        "least_liked_genres": genres[::-1][:5] if len(genres) > 10 else [],
        "favourite_directors": scored("directors", DIRECTOR_PRIOR, 2)[:10],
        "favourite_films": [_film(r) | {"liked": bool(r["liked"])} for r in favourites],
    }
