# Hermes Cinema

Personal cinema assistant running on [Hermes Agent](https://github.com/NousResearch/hermes-agent). It learns tastes from Letterboxd and recommends films over Telegram:

- **"Ce soir"**: 5 films available on French streaming platforms, ranked by taste and watchlist.
- **Wednesday releases**: new theatrical releases matching tastes, with local CGR showtimes.
- **Weekly / monthly recaps**: films watched, ratings, stats.

Full specification (French): [project.md](project.md).

## Architecture

```
Telegram ── Hermes Agent (cron + gateway)
                 ├── MCP letterboxd-taste  ──┐
                 └── MCP cinema-catalog    ──┼── SQLite (tastes + cache)
Admin web UI (FastAPI) ─────────────────────┘
Sources: Letterboxd (CSV + RSS), TMDB, AlloCiné
```

| Path | Content |
|---|---|
| `src/hermes_cinema/db/` | SQLite schema and access |
| `src/hermes_cinema/mcp_servers/letterboxd_taste/` | MCP server: diary, watchlist, stats, taste profile |
| `src/hermes_cinema/mcp_servers/cinema_catalog/` | MCP server: TMDB, streaming availability, releases, showtimes, reviews |
| `src/hermes_cinema/admin/` | Admin web UI: CSV import, DB browser, source status |
| `hermes/skills/` | Hermes skills (LLM instructions), copied to `~/.hermes/skills/` |
| `tests/` | Tests |

## Setup

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # fill in keys
uv run pytest
uv run ruff check .
```

Admin UI in a container (local: [OrbStack](https://orbstack.dev), VPS: Docker):

```bash
docker compose up -d --build   # http://127.0.0.1:8000/health
```

## Usage

```bash
uv run hermes-cinema import-csv data/letterboxd-<user>-<date>.zip  # first import (Letterboxd export)
uv run hermes-cinema refresh-rss                                   # latest diary entries
uv run hermes-cinema enrich                                        # TMDB ids, genres, directors
```

MCP server `letterboxd-taste` (stdio), tools `get_diary`, `get_watchlist`, `get_stats`, `get_taste_profile`, `refresh_from_rss`:

```bash
uv run hermes-cinema mcp-taste
```

MCP server `cinema-catalog` (stdio), tools `movie_details`, `streaming_candidates`, `tonight_candidates`, `showtimes`, `releases_this_week`, `reviews` (France, 24 h cache; set `STREAMING_PLATFORMS` to your subscriptions):

```bash
uv run hermes-cinema mcp-catalog
```

In Hermes `config.yaml`:

```yaml
mcp_servers:
  letterboxd-taste:
    command: uv
    args: ["run", "--directory", "/path/to/hermes-cinema", "hermes-cinema", "mcp-taste"]
  cinema-catalog:
    command: uv
    args: ["run", "--directory", "/path/to/hermes-cinema", "hermes-cinema", "mcp-catalog"]
```

Admin UI (basic auth from `ADMIN_USER` / `ADMIN_PASSWORD`):

```bash
uv run uvicorn hermes_cinema.admin.app:app --reload   # http://127.0.0.1:8000
```

## Contributing

- Gitflow: `feature/*` branches from `develop`, PR into `develop`; releases merged into `main`.
- Conventional Commits.
- `main` and `develop` are protected: changes go through pull requests with passing CI.

## Credits

Streaming availability data provided by [JustWatch](https://www.justwatch.com) via [TMDB](https://www.themoviedb.org). This product uses the TMDB API but is not endorsed or certified by TMDB.
