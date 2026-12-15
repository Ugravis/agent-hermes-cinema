"""Refresh the diary from the public Letterboxd RSS feed (about 50 latest entries)."""

import html
import re
import sqlite3
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import httpx

from hermes_cinema.config import settings
from hermes_cinema.db import track_run
from hermes_cinema.db.films import upsert_diary_entry, upsert_film, upsert_user_film

NS = {"letterboxd": "https://letterboxd.com", "tmdb": "https://themoviedb.org"}
USER_AGENT = "Mozilla/5.0 (compatible; hermes-cinema/0.1)"


@dataclass
class RssEntry:
    title: str
    year: int | None
    tmdb_id: int | None
    watched_on: str
    logged_on: str | None
    rating: float | None
    rewatch: bool
    liked: bool
    review: str | None


def _review_text(description: str) -> str | None:
    """Keep the review paragraphs: drop poster, spoiler notice and 'Watched on' lines."""
    paragraphs = re.findall(r"<p>(.*?)</p>", description, re.S)
    kept = []
    for p in paragraphs:
        p_lines = re.sub(r"<br\s*/?>\s*", "\n", p)
        text = html.unescape(re.sub(r"<[^>]+>", "", p_lines)).strip()
        if not text or text == "This review may contain spoilers." or "<img" in p:
            continue
        if text.startswith("Watched on "):
            continue
        kept.append(text)
    return "\n\n".join(kept) or None


def parse_feed(xml: str) -> list[RssEntry]:
    """Diary entries of the feed. List items and entries without a film are skipped."""
    entries = []
    for item in ET.fromstring(xml).iter("item"):

        def get(tag: str, item=item) -> str | None:
            el = item.find(tag, NS)
            return el.text.strip() if el is not None and el.text else None

        title, watched_on = get("letterboxd:filmTitle"), get("letterboxd:watchedDate")
        if not title or not watched_on:
            continue
        pub_date = get("pubDate")
        is_review = (get("guid") or "").startswith("letterboxd-review-")
        entries.append(
            RssEntry(
                title=title,
                year=int(y) if (y := get("letterboxd:filmYear")) else None,
                tmdb_id=int(t) if (t := get("tmdb:movieId")) else None,
                watched_on=watched_on,
                logged_on=parsedate_to_datetime(pub_date).date().isoformat() if pub_date else None,
                rating=float(r) if (r := get("letterboxd:memberRating")) else None,
                rewatch=get("letterboxd:rewatch") == "Yes",
                liked=get("letterboxd:memberLike") == "Yes",
                review=_review_text(get("description") or "") if is_review else None,
            )
        )
    return entries


def fetch_feed(username: str | None = None) -> str:
    username = username or settings.letterboxd_username
    if not username:
        raise ValueError("LETTERBOXD_USERNAME is not set")
    response = httpx.get(
        f"https://letterboxd.com/{username}/rss/",
        headers={"User-Agent": USER_AGENT},
        timeout=20,
        follow_redirects=True,
    )
    response.raise_for_status()
    return response.text


def refresh(conn: sqlite3.Connection, xml: str | None = None) -> int:
    """Upsert feed entries into the diary. Returns the number of entries processed."""
    with track_run(conn, "letterboxd_rss") as run:
        entries = parse_feed(xml if xml is not None else fetch_feed())
        with conn:
            # Oldest first, so the latest rating ends up in user_films.
            for e in sorted(entries, key=lambda e: (e.watched_on, e.logged_on or "")):
                film_id = upsert_film(conn, e.title, e.year, tmdb_id=e.tmdb_id)
                upsert_diary_entry(
                    conn,
                    film_id,
                    e.watched_on,
                    source="rss",
                    logged_on=e.logged_on,
                    rating=e.rating,
                    rewatch=e.rewatch,
                    liked=e.liked or None,
                    review=e.review,
                )
                state = {"watched": 1}
                if e.rating is not None:
                    state |= {"rating": e.rating, "rated_on": e.logged_on}
                if e.liked:
                    state["liked"] = 1
                upsert_user_film(conn, film_id, **state)
                # Watched after being added: Letterboxd drops it from the watchlist too.
                conn.execute(
                    "DELETE FROM watchlist WHERE film_id = ? "
                    "AND (added_on IS NULL OR added_on <= ?)",
                    (film_id, e.watched_on),
                )
        run["items"] = len(entries)
    return len(entries)
