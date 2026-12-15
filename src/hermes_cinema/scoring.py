"""Deterministic pre-score of an unseen film against the user's tastes (0-5 scale)."""

from statistics import mean

# Weights of the pre-score components, all on a 0-5 scale.
WEIGHTS = {"genres": 0.4, "directors": 0.3, "rating": 0.3}
NEUTRAL = 3.0  # fallback when the user has no ratings yet

# AlloCiné genre -> TMDB French genres (the names used by the taste profile).
ALLOCINE_GENRES = {
    "science fiction": ["Science-Fiction"],
    "epouvante-horreur": ["Horreur"],
    "épouvante-horreur": ["Horreur"],
    "comédie dramatique": ["Comédie", "Drame"],
    "comédie musicale": ["Comédie", "Musique"],
    "policier": ["Crime"],
    "famille": ["Familial"],
    "historique": ["Histoire"],
    "biopic": ["Drame", "Histoire"],
    "espionnage": ["Thriller"],
    "judiciaire": ["Drame", "Crime"],
    "arts martiaux": ["Action"],
    "dessin animé": ["Animation"],
    "concert": ["Musique"],
    "opéra": ["Musique"],
}


def tmdb_genres(allocine_genres: list[str]) -> list[str]:
    """Translate AlloCiné genres to TMDB French genres, deduplicated, order kept."""
    out: list[str] = []
    for g in allocine_genres:
        out += ALLOCINE_GENRES.get(g.casefold(), [g])
    return list(dict.fromkeys(out))


def prescore(genres: list[str], directors: list[str], rating: float | None, aff: dict) -> dict:
    """Score breakdown: genre affinity (mean), best known director, critics rating (out of 5).

    Unknown genres, directors or a missing rating count as the user's average rating.
    """
    base = aff["average"] or NEUTRAL
    genre_scores = [aff["genres"].get(g, base) for g in genres]
    director_scores = [aff["directors"][d] for d in directors if d in aff["directors"]]
    parts = {
        "genres": mean(genre_scores) if genre_scores else base,
        # One favourite director is a strong signal; unknown ones are neutral.
        "directors": max(director_scores) if director_scores else base,
        "rating": rating if rating else base,
    }
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(total, 2), **{k: round(v, 2) for k, v in parts.items()}}
