"""Public film pages to link from messages."""


def film_url(tmdb_id: int | None, lb_uri: str | None = None) -> str | None:
    """Letterboxd page of a film; letterboxd.com/tmdb/<id> redirects to it."""
    return lb_uri or (f"https://letterboxd.com/tmdb/{tmdb_id}" if tmdb_id else None)


def allocine_url(allocine_id: int | None) -> str | None:
    """AlloCiné page of a film, for theater releases that have no TMDB id here."""
    if not allocine_id:
        return None
    return f"https://www.allocine.fr/film/fichefilm_gen_cfilm={allocine_id}.html"
