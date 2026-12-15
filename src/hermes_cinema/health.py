"""Smoke test of every external source, live (no cache), with a Telegram alert on failure.

Scrapers break silently when sites change: each check asserts the parsed data still has
the expected shape, so a broken parser fails here instead of returning empty results.
"""

import sqlite3
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date

import httpx

from hermes_cinema.config import settings
from hermes_cinema.db import track_run
from hermes_cinema.releases import release_wednesday
from hermes_cinema.sources import letterboxd_rss
from hermes_cinema.sources.allocine import AllocineClient
from hermes_cinema.sources.tmdb import TmdbClient

KNOWN_TMDB_ID = 27205  # Inception: stable film with French streaming offers
KNOWN_ALLOCINE_TITLE = "Inception"


class CheckFailed(Exception):
    pass


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def check_letterboxd_rss() -> str:
    entries = letterboxd_rss.parse_feed(letterboxd_rss.fetch_feed())
    _expect(len(entries) > 0, "flux RSS vide ou format changé")
    return f"{len(entries)} entrées"


def check_tmdb(client: TmdbClient | None = None) -> str:
    client = client or TmdbClient()
    details = client.movie_details(KNOWN_TMDB_ID)
    _expect(bool(details.get("title")) and bool(details.get("genres")), "fiche film incomplète")
    if not settings.streaming_enabled:
        return "fiche film OK"
    providers = client.watch_providers(KNOWN_TMDB_ID).get("results", {})
    _expect("FR" in providers, "aucune offre streaming FR")
    return "fiche film et offres FR OK"


def check_allocine_showtimes(client: AllocineClient, today: date) -> str:
    _expect(bool(settings.allocine_cinema_id), "ALLOCINE_CINEMA_ID non défini")
    films = client.showtimes(settings.allocine_cinema_id, today)
    _expect(len(films) > 0, "aucun film à l'affiche (format changé ?)")
    _expect(all(f["title"] for f in films), "films sans titre")
    _expect(any(f["showtimes"] for f in films), "aucune séance lue")
    return f"{len(films)} films à l'affiche"


def check_allocine_releases(client: AllocineClient, today: date) -> str:
    films = client.week_releases(release_wednesday(today))
    _expect(len(films) >= 3, f"seulement {len(films)} sorties lues")
    _expect(all(f["release_date"] for f in films), "dates de sortie illisibles")
    return f"{len(films)} sorties"


def check_allocine_reviews(client: AllocineClient) -> str:
    results = client.search(KNOWN_ALLOCINE_TITLE)
    _expect(len(results) > 0, "recherche vide")
    film = next((r for r in results if r["title"] == KNOWN_ALLOCINE_TITLE), results[0])
    press = client.press_reviews(film["allocine_id"])
    _expect(len(press) > 0 and press[0]["excerpt"], "critiques presse illisibles")
    users = client.user_reviews(film["allocine_id"])
    _expect(len(users) > 0 and users[0]["text"], "critiques spectateurs illisibles")
    return f"{len(press)} critiques presse, {len(users)} spectateurs"


def run_checks(today: date | None = None, allocine: AllocineClient | None = None) -> list[Check]:
    today = today or date.today()
    client = allocine or AllocineClient()
    checks: dict[str, Callable[[], str]] = {
        "Letterboxd RSS": check_letterboxd_rss,
        "TMDB": check_tmdb,
        "AlloCiné séances": lambda: check_allocine_showtimes(client, today),
        "AlloCiné sorties": lambda: check_allocine_releases(client, today),
        "AlloCiné critiques": lambda: check_allocine_reviews(client),
    }
    results = []
    for name, check in checks.items():
        try:
            results.append(Check(name, True, check()))
        except Exception as exc:
            detail = str(exc) if isinstance(exc, CheckFailed) else f"{type(exc).__name__}: {exc}"
            results.append(Check(name, False, detail))
    return results


def alert_message(checks: list[Check]) -> str | None:
    failed = [c for c in checks if not c.ok]
    if not failed:
        return None
    lines = [f"⚠️ Hermes Cinéma : {len(failed)} source(s) en panne"]
    lines += [f"• {c.name} : {c.detail}" for c in failed]
    lines.append("Les recommandations concernées peuvent être incomplètes.")
    return "\n".join(lines)


def send_telegram(text: str, transport: httpx.BaseTransport | None = None) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise ValueError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set to send alerts")
    with httpx.Client(transport=transport, timeout=20) as client:
        response = client.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": settings.telegram_chat_id, "text": text},
        )
        response.raise_for_status()


def smoke(conn: sqlite3.Connection, notify: bool = False, **kwargs) -> dict:
    """Run all checks, record the run in `source_runs` (source `smoke`), alert if asked."""
    checks = run_checks(**kwargs)
    message = alert_message(checks)
    try:
        with track_run(conn, "smoke") as run:
            run["items"] = sum(c.ok for c in checks)
            if message:
                raise CheckFailed("; ".join(f"{c.name}: {c.detail}" for c in checks if not c.ok))
    except CheckFailed:
        pass  # recorded as an error run
    if message and notify:
        send_telegram(message)
    return {"ok": message is None, "checks": [asdict(c) for c in checks], "alert": message}
