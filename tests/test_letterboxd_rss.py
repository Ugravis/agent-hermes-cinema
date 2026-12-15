from hermes_cinema.db.films import upsert_diary_entry, upsert_film
from hermes_cinema.sources.letterboxd_rss import parse_feed, refresh

FEED = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:letterboxd="https://letterboxd.com" xmlns:tmdb="https://themoviedb.org">
<channel>
<item>
  <guid isPermaLink="false">letterboxd-review-1</guid>
  <pubDate>Tue, 17 Nov 2026 06:20:40 +1300</pubDate>
  <letterboxd:watchedDate>2026-11-13</letterboxd:watchedDate>
  <letterboxd:rewatch>No</letterboxd:rewatch>
  <letterboxd:filmTitle>Alien</letterboxd:filmTitle>
  <letterboxd:filmYear>1979</letterboxd:filmYear>
  <letterboxd:memberRating>4.5</letterboxd:memberRating>
  <letterboxd:memberLike>Yes</letterboxd:memberLike>
  <tmdb:movieId>348</tmdb:movieId>
  <description><![CDATA[ <p><img src="https://x/poster.jpg"/></p>
  <p><em>This review may contain spoilers.</em></p> <p>Tense &amp; scary.<br />Again!</p>
  ]]></description>
</item>
<item>
  <guid isPermaLink="false">letterboxd-watch-2</guid>
  <pubDate>Mon, 16 Nov 2026 10:00:00 +0000</pubDate>
  <letterboxd:watchedDate>2026-11-10</letterboxd:watchedDate>
  <letterboxd:rewatch>Yes</letterboxd:rewatch>
  <letterboxd:filmTitle>Heat</letterboxd:filmTitle>
  <letterboxd:filmYear>1995</letterboxd:filmYear>
  <letterboxd:memberLike>No</letterboxd:memberLike>
  <tmdb:movieId>949</tmdb:movieId>
  <description><![CDATA[ <p><img src="https://x/p.jpg"/></p>
  <p>Watched on Tuesday November 10, 2026.</p> ]]></description>
</item>
<item>
  <guid isPermaLink="false">letterboxd-list-3</guid>
  <title>My list</title>
  <description>A list</description>
</item>
</channel>
</rss>"""


def test_parse_feed():
    alien, heat = parse_feed(FEED)
    assert (alien.title, alien.year, alien.tmdb_id) == ("Alien", 1979, 348)
    assert (alien.watched_on, alien.logged_on, alien.rating) == ("2026-11-13", "2026-11-17", 4.5)
    assert alien.liked and not alien.rewatch
    assert alien.review == "Tense & scary.\nAgain!"
    assert heat.rewatch and heat.rating is None and heat.review is None


def test_refresh_merges_with_csv_entries(conn):
    film_id = upsert_film(conn, "Alien", 1979, lb_uri="https://boxd.it/a1")
    upsert_diary_entry(conn, film_id, "2026-11-13", source="csv", rating=4.0, tags="cinema")
    conn.execute("INSERT INTO watchlist (film_id, added_on) VALUES (?, '2026-01-01')", (film_id,))
    heat_id = upsert_film(conn, "Heat", 1995)
    # Re-added to the watchlist after the RSS viewing: must stay.
    conn.execute("INSERT INTO watchlist (film_id, added_on) VALUES (?, '2026-11-20')", (heat_id,))

    assert refresh(conn, FEED) == 2
    assert refresh(conn, FEED) == 2  # idempotent

    assert conn.execute("SELECT count(*) FROM films").fetchone()[0] == 2
    assert conn.execute("SELECT count(*) FROM diary_entries").fetchone()[0] == 2
    row = conn.execute(
        "SELECT f.tmdb_id, d.rating, d.tags, d.review, d.liked, d.source, u.rating AS current "
        "FROM films f JOIN diary_entries d ON d.film_id = f.id "
        "JOIN user_films u ON u.film_id = f.id WHERE f.id = ?",
        (film_id,),
    ).fetchone()
    assert (row["tmdb_id"], row["rating"], row["current"]) == (348, 4.5, 4.5)
    assert (row["tags"], row["review"], row["liked"], row["source"]) == (
        "cinema",
        "Tense & scary.\nAgain!",
        1,
        "csv",
    )
    watchlist = [r[0] for r in conn.execute("SELECT film_id FROM watchlist")]
    assert watchlist == [heat_id]
