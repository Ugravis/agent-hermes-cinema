"""Import a Letterboxd data export (zip or extracted folder)."""

import csv
import io
import sqlite3
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from hermes_cinema.db import track_run
from hermes_cinema.db.films import upsert_diary_entry, upsert_film, upsert_user_film


@dataclass
class ImportReport:
    films: int = 0
    diary_entries: int = 0
    ratings: int = 0
    reviews: int = 0
    likes: int = 0
    watchlist: int = 0
    missing_files: list[str] = field(default_factory=list)


def _read_export(path: Path) -> dict[str, list[dict]]:
    """Return {relative csv path: rows} from a zip or a folder."""
    tables = {}
    if path.is_dir():
        for f in path.rglob("*.csv"):
            tables[f.relative_to(path).as_posix()] = list(csv.DictReader(f.open(encoding="utf-8")))
        return tables
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if name.endswith(".csv"):
                text = io.TextIOWrapper(zf.open(name), encoding="utf-8")
                tables[name] = list(csv.DictReader(text))
    return tables


def _year(row: dict) -> int | None:
    return int(row["Year"]) if row.get("Year") else None


def _rating(row: dict) -> float | None:
    return float(row["Rating"]) if row.get("Rating") else None


def _film(conn: sqlite3.Connection, row: dict, *, film_uri: bool) -> int:
    # In watched/ratings/watchlist/likes the URI is the film's; in diary/reviews it is the entry's.
    uri = row.get("Letterboxd URI") if film_uri else None
    return upsert_film(conn, row["Name"], _year(row), lb_uri=uri)


def import_export(conn: sqlite3.Connection, path: Path | str) -> ImportReport:
    """Idempotent import. The watchlist is replaced by the export's snapshot."""
    tables = _read_export(Path(path))
    report = ImportReport()
    expected = ["watched.csv", "ratings.csv", "diary.csv", "reviews.csv", "watchlist.csv"]
    report.missing_files = [f for f in expected if f not in tables]

    with track_run(conn, "letterboxd_csv") as run, conn:
        for row in tables.get("watched.csv", []):
            upsert_user_film(conn, _film(conn, row, film_uri=True), watched=1)
        for row in tables.get("ratings.csv", []):
            film_id = _film(conn, row, film_uri=True)
            upsert_user_film(conn, film_id, watched=1, rating=_rating(row), rated_on=row["Date"])
            report.ratings += 1
        for row in tables.get("likes/films.csv", []):
            upsert_user_film(conn, _film(conn, row, film_uri=True), liked=1)
            report.likes += 1

        for name, has_review in (("diary.csv", False), ("reviews.csv", True)):
            for row in tables.get(name, []):
                film_id = _film(conn, row, film_uri=False)
                upsert_diary_entry(
                    conn,
                    film_id,
                    row.get("Watched Date") or row["Date"],
                    source="csv",
                    logged_on=row["Date"],
                    rating=_rating(row),
                    rewatch=row.get("Rewatch") == "Yes",
                    review=((row.get("Review") or "").strip() or None) if has_review else None,
                    tags=row.get("Tags") or None,
                )
                upsert_user_film(conn, film_id, watched=1)
                if has_review:
                    report.reviews += 1
                else:
                    report.diary_entries += 1

        if "watchlist.csv" in tables:
            conn.execute("DELETE FROM watchlist")
            for row in tables["watchlist.csv"]:
                conn.execute(
                    "INSERT OR REPLACE INTO watchlist (film_id, added_on) VALUES (?, ?)",
                    (_film(conn, row, film_uri=True), row["Date"]),
                )
                report.watchlist += 1

        report.films = conn.execute("SELECT count(*) FROM films").fetchone()[0]
        run["items"] = report.diary_entries + report.ratings + report.watchlist
    return report
