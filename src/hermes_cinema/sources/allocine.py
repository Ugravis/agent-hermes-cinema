"""AlloCiné scraping: theater showtimes (JSON endpoint), weekly releases and reviews (HTML).

AlloCiné has no public API. Parsers are pure functions over the raw responses, so a site
change shows up as a failing parse (see the source health check), not as silent bad data.
"""

import re
import time
import unicodedata
from datetime import date
from urllib.parse import quote

import httpx
from selectolax.lexbor import LexborHTMLParser

BASE_URL = "https://www.allocine.fr"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131 Safari/537.36"
)
MAX_PAGES = 5

# Showtime groups of the JSON endpoint. "multiple" mixes versions: see `diffusionVersion`.
_GROUP_VERSIONS = {
    "original": "VO",
    "original_st": "VOST",
    "original_sme": "VOST SME",
    "multiple_st": "VOST",
    "multiple_sme": "VOST SME",
}
_DIFFUSION_VERSIONS = {"ORIGINAL": "VO", "DUBBED": "VF", "LOCAL": "VF"}
_MONTHS = {
    m: i
    for i, m in enumerate(
        "janvier février mars avril mai juin juillet août septembre octobre novembre "
        "décembre".split(),
        start=1,
    )
}


class AllocineClient:
    """Polite HTTP client: browser user agent, one request per `min_interval` seconds."""

    def __init__(self, *, transport: httpx.BaseTransport | None = None, min_interval: float = 1.0):
        self._client = httpx.Client(
            base_url=BASE_URL,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "fr-FR,fr;q=0.9"},
            transport=transport,
            timeout=20,
            follow_redirects=True,
        )
        self._min_interval = min_interval
        self._last_call = 0.0

    def get(self, path: str) -> httpx.Response:
        wait = self._min_interval - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()
        response = self._client.get(path)
        response.raise_for_status()
        return response

    def showtimes(self, theater_id: str, day: date) -> list[dict]:
        """Films showing in a theater on a day, with their showtimes."""
        films = []
        for page in range(1, MAX_PAGES + 1):
            suffix = f"p-{page}/" if page > 1 else ""
            data = self.get(
                f"/_/showtimes/theater-{theater_id}/d-{day.isoformat()}/{suffix}"
            ).json()
            if data.get("error"):
                raise ValueError(f"AlloCiné showtimes error: {data.get('message')}")
            films += parse_showtimes(data)
            if page >= int((data.get("pagination") or {}).get("totalPages") or 1):
                break
        return films

    def week_releases(self, wednesday: date) -> list[dict]:
        """Films released in France the week starting on `wednesday` (agenda page)."""
        films: dict[int, dict] = {}
        for page in range(1, MAX_PAGES + 1):
            suffix = f"?page={page}" if page > 1 else ""
            found = parse_cards(self.get(f"/film/agenda/sem-{wednesday.isoformat()}/{suffix}").text)
            new = [f for f in found if f["allocine_id"] not in films]
            films |= {f["allocine_id"]: f for f in new}
            if not new:
                break
        return list(films.values())

    def search(self, query: str) -> list[dict]:
        """Films matching a title: allocine_id, title, year, directors."""
        data = self.get(f"/_/autocomplete/{quote(query, safe='')}").json()
        return [
            {
                "allocine_id": int(r["entity_id"]),
                "title": r.get("label"),
                "year": int(y) if (y := (r.get("data") or {}).get("year")) else None,
                "directors": (r.get("data") or {}).get("director_name") or [],
            }
            for r in data.get("results", [])
            if r.get("entity_type") == "movie"
        ]

    def press_reviews(self, allocine_id: int) -> list[dict]:
        return parse_press_reviews(
            self.get(f"/film/fichefilm-{allocine_id}/critiques/presse/").text
        )

    def user_reviews(self, allocine_id: int) -> list[dict]:
        path = f"/film/fichefilm-{allocine_id}/critiques/spectateurs/"
        return parse_user_reviews(self.get(path).text)


def normalize_title(title: str) -> str:
    """Casefolded, accent-free, alphanumeric only: "Changer l'eau" -> "changerleau"."""
    decomposed = unicodedata.normalize("NFKD", title.casefold())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in decomposed if not unicodedata.combining(c)))


def best_match(results: list[dict], title: str, year: int | None = None) -> dict | None:
    """Search result closest to `title` (exact, then contained), then to `year`.

    The autocomplete endpoint can put a promoted film first, so its order is only a tiebreak.
    """
    wanted = normalize_title(title)

    def rank(item: tuple[int, dict]) -> tuple[int, int, int]:
        position, r = item
        got = normalize_title(r.get("title") or "")
        closeness = 0 if got == wanted else 1 if wanted in got or got in wanted else 2
        near = bool(year and r.get("year") and abs(r["year"] - year) <= 1)
        return (closeness, not near, position)

    ranked = sorted(enumerate(results), key=rank)
    return ranked[0][1] if ranked and rank(ranked[0])[0] < 2 else None


def _clean(text: str | None) -> str | None:
    if not text:
        return None
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip() or None


def _rating(text: str | None) -> float | None:
    """'3,3' -> 3.3; '--' or empty -> None."""
    m = re.search(r"\d+(?:[,.]\d+)?", text or "")
    return float(m[0].replace(",", ".")) if m else None


def parse_french_date(text: str | None) -> str | None:
    """'16 décembre 2026' -> '2026-12-16'."""
    m = re.search(r"(\d{1,2})(?:er)? (\w+) (\d{4})", text or "")
    if not m or m[2].lower() not in _MONTHS:
        return None
    return date(int(m[3]), _MONTHS[m[2].lower()], int(m[1])).isoformat()


def parse_showtimes(data: dict) -> list[dict]:
    films = []
    for result in data.get("results") or []:
        movie = result.get("movie")
        if not movie:  # events without a film
            continue
        times = []
        for group, showtimes in (result.get("showtimes") or {}).items():
            for s in showtimes or []:
                if not s.get("startsAt"):
                    continue
                version = _GROUP_VERSIONS.get(group) or _DIFFUSION_VERSIONS.get(
                    s.get("diffusionVersion"), "VF"
                )
                times.append(
                    {
                        "time": s["startsAt"][11:16],
                        "version": version,
                        "experience": s.get("experience") or [],
                    }
                )
        times.sort(key=lambda t: t["time"])
        stats = movie.get("stats") or {}
        releases = movie.get("releases") or [{}]
        films.append(
            {
                "allocine_id": movie.get("internalId"),
                "title": movie.get("title"),
                "original_title": movie.get("originalTitle"),
                "release_date": ((releases[0] or {}).get("releaseDate") or {}).get("date"),
                "runtime": movie.get("runtime"),
                "genres": [g.get("translate") for g in movie.get("genres") or []],
                "directors": [
                    " ".join(
                        filter(None, [c["person"].get("firstName"), c["person"].get("lastName")])
                    )
                    for c in movie.get("credits") or []
                    if (c.get("position") or {}).get("name") == "DIRECTOR" and c.get("person")
                ],
                "press_rating": ((stats.get("pressReview") or {}).get("score")),
                "user_rating": ((stats.get("userRating") or {}).get("score")),
                "synopsis": _clean(movie.get("synopsis")),
                "showtimes": times,
            }
        )
    return films


def parse_cards(html: str) -> list[dict]:
    """Film cards of AlloCiné list pages (agenda, weekly releases)."""
    films = []
    for card in LexborHTMLParser(html).css(".card.entity-card"):
        link = card.css_first(".meta-title-link")
        m = re.search(r"cfilm=(\d+)", (link.attributes.get("href") or "") if link else "")
        if not m:
            continue
        info = card.css_first(".meta-body-info")
        ratings = {}
        for item in card.css(".rating-item"):
            text = item.text(separator=" ")
            if "Presse" in text:
                ratings["press_rating"] = _rating(text)
            elif "Spectateurs" in text:
                ratings["user_rating"] = _rating(text)
        direction = card.css_first(".meta-body-direction")
        actors = card.css_first(".meta-body-actor")
        synopsis = card.css_first(".content-txt")
        info_text = _clean(info.text(separator=" ")) if info else ""
        runtime = re.search(r"\d+h \d+min", info_text or "")
        films.append(
            {
                "allocine_id": int(m[1]),
                "title": link.text(strip=True),
                "release_date": parse_french_date(
                    card.css_first(".date").text() if card.css_first(".date") else None
                ),
                "runtime": runtime[0] if runtime else None,
                "genres": [
                    g.text(strip=True) for g in (info.css(".dark-grey-link") if info else [])
                ],
                "directors": _names(direction.text(separator=" ") if direction else "", "De"),
                "cast": _names(actors.text(separator=" ") if actors else "", "Avec"),
                "press_rating": ratings.get("press_rating"),
                "user_rating": ratings.get("user_rating"),
                "synopsis": _clean(synopsis.text()) if synopsis else None,
            }
        )
    return films


def _names(text: str, prefix: str) -> list[str]:
    text = re.sub(rf"^\s*{prefix}\s+", "", _clean(text) or "")
    return [n.strip() for n in text.split(",") if n.strip()]


def parse_press_reviews(html: str) -> list[dict]:
    reviews = []
    for item in LexborHTMLParser(html).css(".reviews-press-comment .item"):
        stars = item.css_first(".rating-mdl")
        m = re.search(r"\bn(\d{2})\b", stars.attributes.get("class") or "") if stars else None
        source, text = item.css_first(".title"), item.css_first(".text")
        author = item.css_first(".author")
        reviews.append(
            {
                "source": source.text(strip=True) if source else None,
                "author": _clean(author.text()).removeprefix("par ") if author else None,
                "rating": int(m[1]) / 10 if m else None,
                "excerpt": _clean(text.text()) if text else None,
            }
        )
    return reviews


def parse_user_reviews(html: str) -> list[dict]:
    reviews = []
    for card in LexborHTMLParser(html).css(".review-card"):
        note, content = card.css_first(".stareval-note"), card.css_first(".review-card-content")
        when = card.css_first(".review-card-meta-date")
        reviews.append(
            {
                "rating": _rating(note.text()) if note else None,
                "date": parse_french_date(when.text()) if when else None,
                "text": _clean(content.text()) if content else None,
            }
        )
    return reviews
