import asyncio
import json
from contextlib import nullcontext
from datetime import date

import httpx

from hermes_cinema.catalog import Catalog
from hermes_cinema.sources import allocine
from hermes_cinema.sources.allocine import AllocineClient


def movie(internal_id, title, **extra):
    return {
        "internalId": internal_id,
        "title": title,
        "originalTitle": extra.get("original", title),
        "runtime": "2h 18min",
        "releases": [{"releaseDate": {"date": "2026-12-16"}}],
        "genres": [{"translate": "Drame"}],
        "credits": [
            {
                "person": {"firstName": "Jean-Pierre", "lastName": "Jeunet"},
                "position": {"name": "DIRECTOR"},
            },
            {"person": {"firstName": "Leïla", "lastName": "Bekhti"}, "position": {"name": "ACTOR"}},
        ],
        "stats": {"pressReview": {"score": 3.34}, "userRating": {"score": 4.11}},
        "synopsis": "<p class='bo-p'>Violette est  garde-cimetière.</p>",
    }


def show(hour, version=None, experience=None):
    return {
        "startsAt": f"2026-12-16T{hour}:00",
        "diffusionVersion": version,
        "experience": experience,
    }


SHOWTIMES = {
    1: {
        "error": False,
        "pagination": {"page": 1, "totalPages": 2},
        "results": [
            {
                "movie": movie(1000018371, "Changer l'eau des fleurs"),
                "showtimes": {
                    "multiple": [show("20:30", "LOCAL"), show("14:00", "DUBBED", ["ICE"])],
                    "original_st": [show("17:15", "ORIGINAL")],
                    "original": [],
                },
            },
            {"movie": None, "showtimes": {}},
        ],
    },
    2: {
        "error": False,
        "pagination": {"page": "2", "totalPages": 2},
        "results": [
            {"movie": movie(2, "Dune"), "showtimes": {"multiple": [show("18:00", "ORIGINAL")]}}
        ],
    },
}

CARD = """
<div class="card entity-card entity-card-list cf">
  <h2 class="meta-title"><a class="meta-title-link" href="/film/fichefilm_gen_cfilm={id}.html">{title}</a></h2>
  <div class="meta-body">
    <div class="meta-body-item meta-body-info">
      <span class="date">{date}</span><span class="spacer">|</span> 2h 18min <span class="spacer">|</span>
      <span class="xXx dark-grey-link">Drame</span>, <span class="xXx dark-grey-link">Comédie</span>
    </div>
    <div class="meta-body-item meta-body-direction"><span class="light">De</span> <span>Jean-Pierre Jeunet</span></div>
    <div class="meta-body-item meta-body-actor"><span class="light">Avec</span> <span>Leïla Bekhti</span>, <span>Melvil Poupaud</span></div>
  </div>
  <div class="rating-holder">
    <div class="rating-item"><span class="rating-title">Presse</span><span class="stareval-note">3,3</span></div>
    <div class="rating-item"><span class="rating-title">Spectateurs</span><span class="stareval-note">--</span></div>
  </div>
  <div class="synopsis"><div class="content-txt">Violette, la quarantaine.</div></div>
</div>
"""
AGENDA = (
    "<main>"
    + CARD.format(id=1000018371, title="Changer l'eau des fleurs", date="16 décembre 2026")
    + CARD.format(id=4478, title="Le Père Noël est une ordure", date="25 août 1982")
    + "</main>"
)

PRESS = """
<div class="reviews-press-comment">
  <div class="item hred"><h2 class="title"><span>Abus de Ciné</span></h2>
    <div class="eval-holder"><div class="stareval"><div class="rating-mdl n45 stareval-stars"></div></div>
    <span class="author"> par Olivier Bachelard </span></div>
    <p class="text"> Une mise en scène virtuose. </p></div>
  <div class="item hred"><h2 class="title"><span>Le Monde</span></h2>
    <div class="eval-holder"><div class="stareval"><div class="rating-mdl n20 stareval-stars"></div></div></div>
    <p class="text">Trop sucré.</p></div>
</div>
"""
USERS = """
<div class="hred review-card cf">
  <div class="review-card-review-holder">
    <div class="review-card-meta"><span class="stareval-note">4,5</span>
      <span class="review-card-meta-date light">Publiée le 11 décembre 2026</span></div>
    <div class="content-txt review-card-content">Un petit chef d'œuvre.</div>
  </div>
</div>
"""
SEARCH = {
    "results": [
        {
            "entity_type": "movie",
            "entity_id": "269068",
            "label": "Avengers: Doomsday",
            "data": {"year": "2026"},
        },
        {"entity_type": "person", "entity_id": "1", "label": "Jeunet"},
        {
            "entity_type": "movie",
            "entity_id": "1000018371",
            "label": "Changer l'eau des fleurs",
            "data": {"year": "2026", "director_name": ["Jean-Pierre Jeunet"]},
        },
    ]
}


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.startswith("/_/showtimes/theater-P0001/d-2026-12-16/"):
        page = 2 if path.endswith("p-2/") else 1
        return httpx.Response(200, json=SHOWTIMES[page])
    if path.startswith("/film/agenda/sem-2026-12-16/"):
        page = request.url.params.get("page", "1")
        return httpx.Response(200, text=AGENDA if page == "1" else AGENDA)
    if path.startswith("/_/autocomplete/"):
        return httpx.Response(200, json=SEARCH)
    if path.endswith("/critiques/presse/"):
        return httpx.Response(200, text=PRESS)
    if path.endswith("/critiques/spectateurs/"):
        return httpx.Response(200, text=USERS)
    return httpx.Response(404)


def client() -> AllocineClient:
    return AllocineClient(transport=httpx.MockTransport(handler), min_interval=0)


def test_showtimes_pages_and_versions():
    films = client().showtimes("P0001", date(2026, 12, 16))
    assert [f["title"] for f in films] == ["Changer l'eau des fleurs", "Dune"]
    first = films[0]
    assert first["directors"] == ["Jean-Pierre Jeunet"]
    assert (first["press_rating"], first["user_rating"]) == (3.34, 4.11)
    assert first["synopsis"] == "Violette est garde-cimetière."
    assert [(t["time"], t["version"], t["experience"]) for t in first["showtimes"]] == [
        ("14:00", "VF", ["ICE"]),
        ("17:15", "VOST", []),
        ("20:30", "VF", []),
    ]
    assert films[1]["showtimes"][0]["version"] == "VO"


def test_week_releases_stops_when_pages_repeat():
    films = client().week_releases(date(2026, 12, 16))
    assert [f["allocine_id"] for f in films] == [1000018371, 4478]
    f = films[0]
    assert (f["release_date"], f["runtime"]) == ("2026-12-16", "2h 18min")
    assert f["genres"] == ["Drame", "Comédie"]
    assert f["directors"] == ["Jean-Pierre Jeunet"]
    assert f["cast"] == ["Leïla Bekhti", "Melvil Poupaud"]
    assert (f["press_rating"], f["user_rating"]) == (3.3, None)
    assert films[1]["release_date"] == "1982-08-25"


def test_search_and_best_match():
    results = client().search("changer l'eau des fleurs")
    assert [r["allocine_id"] for r in results] == [269068, 1000018371]
    assert allocine.best_match(results, "Changer l’eau des fleurs")["allocine_id"] == 1000018371
    assert allocine.best_match(results, "Totally unknown") is None


def test_reviews():
    press = client().press_reviews(1)
    assert press[0] == {
        "source": "Abus de Ciné",
        "author": "Olivier Bachelard",
        "rating": 4.5,
        "excerpt": "Une mise en scène virtuose.",
    }
    assert press[1]["author"] is None and press[1]["rating"] == 2.0
    assert client().user_reviews(1) == [
        {"rating": 4.5, "date": "2026-12-11", "text": "Un petit chef d'œuvre."}
    ]


def test_parse_french_date():
    assert allocine.parse_french_date("1er janvier 2027") == "2027-01-01"
    assert allocine.parse_french_date("bientôt") is None


def test_showtimes_tool_cached(conn, monkeypatch):
    from hermes_cinema.mcp_servers.cinema_catalog import server

    calls = []

    def counting():
        calls.append(1)
        return client()

    catalog = Catalog(conn, platforms="", allocine_factory=counting, theater_id="P0001")
    monkeypatch.setattr(server, "_catalog", lambda: nullcontext(catalog))
    result = asyncio.run(server.server.call_tool("showtimes", {"day": "2026-12-16"}))
    payload = json.loads(result.content[0].text)
    assert payload["count"] == 2
    assert payload["films"][0]["showtimes"] == ["14:00 VF ICE", "17:15 VOST", "20:30 VF"]
    asyncio.run(server.server.call_tool("showtimes", {"day": "2026-12-16"}))
    assert len(calls) == 1  # second call served from cache


def test_reviews_by_title_cached(conn):
    calls = []

    def counting():
        calls.append(1)
        return client()

    catalog = Catalog(conn, platforms="", allocine_factory=counting, theater_id="P0001")
    result = catalog.reviews("Changer l'eau des fleurs", 2026)
    assert (result["found"], result["allocine_id"]) == (True, 1000018371)
    assert result["press"]["count"] == 2
    assert result["press"]["average_rating"] == 3.25
    assert result["spectators"]["reviews"][0]["rating"] == 4.5
    assert catalog.reviews("Changer l'eau des fleurs", 2026) == result
    assert catalog.reviews("Nothing like it") == {"found": False, "query": "Nothing like it"}
    assert len(calls) == 1  # one client, built lazily on the first miss
