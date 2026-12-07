from hermes_cinema.sources.letterboxd_csv import import_export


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
