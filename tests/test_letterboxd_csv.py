import zipfile

import pytest

from hermes_cinema.sources.letterboxd_csv import import_export

FILES = {
    "watched.csv": "Date,Name,Year,Letterboxd URI\n"
    "2026-01-01,Alien,1979,https://boxd.it/a1\n"
    "2026-01-01,Heat,1995,https://boxd.it/h1\n",
    "ratings.csv": "Date,Name,Year,Letterboxd URI,Rating\n2026-01-02,Alien,1979,https://boxd.it/a1,4.5\n",
    "diary.csv": "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n"
    "2026-01-02,Alien,1979,https://boxd.it/d1,4.5,,,2026-01-01\n"
    "2026-01-03,Heat,1995,https://boxd.it/d2,,Yes,vu au cinéma,2026-01-03\n",
    "reviews.csv": "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Review,Tags,Watched Date\n"
    '2026-01-02,Alien,1979,https://boxd.it/r1,4.5,,"Great, tense. ",,2026-01-01\n',
    "watchlist.csv": "Date,Name,Year,Letterboxd URI\n2026-01-05,Dune,2021,https://boxd.it/w1\n",
    "likes/films.csv": "Date,Name,Year,Letterboxd URI\n2026-01-02,Alien,1979,https://boxd.it/a1\n",
}


@pytest.fixture
def export_zip(tmp_path):
    path = tmp_path / "letterboxd-export.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in FILES.items():
            zf.writestr(name, content)
    return path


def test_import(conn, export_zip):
    report = import_export(conn, export_zip)
    assert (report.films, report.diary_entries, report.reviews) == (3, 2, 1)
    assert (report.ratings, report.likes, report.watchlist) == (1, 1, 1)
    assert report.missing_files == []

    alien = conn.execute(
        "SELECT f.lb_uri, u.rating, u.liked, u.watched, d.review, d.rating AS diary_rating "
        "FROM films f JOIN user_films u ON u.film_id = f.id "
        "JOIN diary_entries d ON d.film_id = f.id WHERE f.lb_title = 'Alien'"
    ).fetchone()
    assert alien["lb_uri"] == "https://boxd.it/a1"
    assert (alien["rating"], alien["liked"], alien["watched"]) == (4.5, 1, 1)
    assert (alien["review"], alien["diary_rating"]) == ("Great, tense.", 4.5)

    heat = conn.execute(
        "SELECT d.rewatch, d.rating, d.tags FROM diary_entries d "
        "JOIN films f ON f.id = d.film_id WHERE f.lb_title = 'Heat'"
    ).fetchone()
    assert (heat["rewatch"], heat["rating"], heat["tags"]) == (1, None, "vu au cinéma")


def test_import_is_idempotent(conn, export_zip):
    import_export(conn, export_zip)
    import_export(conn, export_zip)
    counts = [
        conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in ("films", "diary_entries", "watchlist")
    ]
    assert counts == [3, 2, 1]
    runs = conn.execute("SELECT count(*) FROM source_runs WHERE status = 'ok'").fetchone()[0]
    assert runs == 2


def test_watchlist_is_replaced(conn, export_zip, tmp_path):
    import_export(conn, export_zip)
    folder = tmp_path / "export"
    folder.mkdir()
    (folder / "watchlist.csv").write_text(
        "Date,Name,Year,Letterboxd URI\n2026-02-01,Heat,1995,https://boxd.it/h1\n"
    )
    report = import_export(conn, folder)
    titles = [
        r[0]
        for r in conn.execute("SELECT f.lb_title FROM watchlist w JOIN films f ON f.id = w.film_id")
    ]
    assert titles == ["Heat"]
    assert "diary.csv" in report.missing_files
