# Assistant ciné personnel (agent Hermes)

Agent Hermes installé sur le serveur, qui connaît mes goûts cinéma grâce à Letterboxd et me conseille des films via un bot Telegram.

## Fonctionnalités

| Fonction | Déclenchement | Contenu |
|---|---|---|
| **« Ce soir »** | commande Telegram | 5 films de ma watchlist, choisis selon mes notes et mes commentaires Letterboxd, avec un court résumé des critiques. Filtre par plateforme de streaming désactivé pour le moment (`STREAMING_ENABLED`) |
| **Fiche film** | commande Telegram `/film <titre>` | affiche, fiche, critiques, mon historique avec le film et avis selon mes goûts |
| **Sorties nationales du mercredi** | auto, chaque mercredi | les nouveautés en salle qui collent à mes goûts, avec les horaires du CGR local pour les films qui y sont. Résumé des critiques |
| **Bilan hebdo** | auto, chaque semaine | films vus, notes, stats de la semaine, avec résumé perso |
| **Bilan mensuel** | auto, chaque mois | stats du mois (nombre, notes moyennes, genres, réalisateurs…), avec résumé perso |
| **Bilan annuel** | auto, le 1er janvier, ou à la demande | stats de l'année, mois par mois, top 5, déception, avec résumé perso |

## Sources de données

- **Letterboxd** (source de vérité pour mes goûts personnels) : pas d'API publique, donc
  - **export CSV** importé à la main une première fois → historique complet (films vus, notes, watchlist).
  - **flux RSS** du profil → mises à jour du journal et des notes (≈ 50 dernières entrées). Chaque item contient `tmdb:movieId` : jointure directe avec TMDB, sans matching par titre.
  - watchlist : ré-import CSV manuel, scraping léger en appoint (attention : Cloudflare peut bloquer l'IP du VPS).
- **TMDB** : fiches films (genres, réalisateurs), sorties en France (`release_dates`), et **disponibilité streaming FR** via `/movie/{id}/watch/providers` et `/discover/movie?watch_region=FR` (données fournies par JustWatch, attribution obligatoire). → Pas de scraper JustWatch.
- **AlloCiné** (scraping) : critiques presse et spectateurs, **séances du CGR local** (AlloCiné liste les horaires par cinéma), et sorties de la semaine en complément de TMDB.

Les goûts (films vus, notes, genres, réalisateurs préférés) sont stockés sur le serveur dans une base **SQLite**, rafraîchie régulièrement. Les données externes (disponibilité streaming, séances, critiques) y sont mises en cache (TTL ≈ 24 h).

## Serveurs MCP

Deux serveurs MCP (Python, SDK `mcp`), exposés à Hermes :

| Serveur | Rôle | Outils |
|---|---|---|
| **`letterboxd-taste`** | mes données perso (SQLite) | `get_diary(from, to)`, `get_reviews(from, to)` (mes commentaires), `get_watchlist()`, `get_stats(period)`, `get_taste_profile()` (genres/réalisateurs préférés), `refresh_from_rss()` |
| **`cinema-catalog`** | données externes (TMDB, AlloCiné) | `film_sheet(title)`, `streaming_candidates(tmdb_ids)` (si streaming activé), `releases_this_week()`, `showtimes(cinema, date)`, `reviews(movie)`, `movie_details(tmdb_id)` |

Les deux serveurs partagent la même base SQLite (perso + cache).

## Interface web d'administration

Petite interface dédiée **uniquement à la gestion du projet** (pas de recommandations dedans) :

- import du CSV Letterboxd (upload du zip d'export)
- consultation du contenu de la base (films vus, notes, watchlist, cache)
- état des sources : dernier refresh RSS, dernier scraping AlloCiné, erreurs
- boutons de rafraîchissement manuel

- **Code** : Python, **FastAPI + Jinja2 + HTMX** (rendu côté serveur, pas de build front), dans `src/hermes_cinema/admin/`. Même codebase et même SQLite que les MCP.
- **Où** : conteneur Docker (`compose.yml`) sur le VPS, exposé uniquement sur `127.0.0.1:8000`. Accès via tunnel SSH (`ssh -L 8000:127.0.0.1:8000 vps`) ou Tailscale, auth basique en plus. En local : même conteneur sous **OrbStack**.

## Stack technique

- **Serveur** : le VPS PulseHeberge (Debian), avec Hermes.
- **Agent** : Hermes Agent, connecté aux deux serveurs MCP.
- **Base** : SQLite.
- **Telegram** : passerelle intégrée d'Hermes (`hermes gateway`), bot créé via @BotFather (API officielle, gratuite, aucun numéro dédié). Token dans `TELEGRAM_BOT_TOKEN`, liste blanche avec `TELEGRAM_ALLOWED_USERS` (ID numérique, via @userinfobot), canal de livraison des crons avec `/sethome` ou `TELEGRAM_HOME_CHANNEL`.
- **Envois automatiques** : le cron intégré d'Hermes, qui tourne dans la passerelle et livre directement sur Telegram (`deliver: telegram`).

## Rôle du LLM

| Tâche | LLM | Script (déterministe) |
|---|---|---|
| Récupérer les données (RSS, TMDB, AlloCiné) | | ✅ |
| Calculer les stats (nombre, moyennes, top genres/réalisateurs) | | ✅ |
| Filtrer les films disponibles (streaming, séances du jour) | | ✅ |
| Pré-scorer les candidats (genres, réalisateurs, note TMDB) | | ✅ |
| Classer les ~15 meilleurs candidats selon mes goûts, mes commentaires Letterboxd et ma watchlist | ✅ | |
| Résumer les critiques presse et spectateurs | ✅ | |
| Expliquer en une phrase pourquoi un film me correspond | ✅ | |
| Rédiger les bilans hebdo/mensuel/annuel (« résumé perso ») | ✅ | |
| Comprendre la commande Telegram (« ce soir ») | ✅ | |

**-> Les scripts fournissent des données, et le LLM choisit, résume et rédige**.

« Ce soir » : candidats = watchlist (∩ disponible en streaming FR si `STREAMING_ENABLED=true`), pré-score déterministe, puis ~15 candidats envoyés au LLM (pas toute la watchlist).

## Étapes

0. **Initialisation** : structure du repo (`src/hermes_cinema/mcp_servers/letterboxd_taste/`, `mcp_servers/cinema_catalog/`, `admin/`, `db/`, `tests/`), `pyproject.toml` (uv), `.gitignore` (`.env`, `*.db`, exports CSV), `.env.example` (clé TMDB, etc.), README, création du dépôt GitHub et premier push.
1. **Base de goûts** : schéma SQLite, import CSV Letterboxd, refresh RSS, enrichissement TMDB.
2. **Interface admin** : import CSV, consultation de la base, état des sources.
3. **MCP `letterboxd-taste`** + **bilans hebdo/mensuel** (cron Hermes → Telegram).
4. **MCP `cinema-catalog`** (TMDB) + **« Ce soir »**.
5. **Sorties du mercredi** + séances CGR via AlloCiné.
6. **Critiques AlloCiné**.

## Points d'attention

- Le scraping (Letterboxd watchlist, AlloCiné) peut casser si les sites changent : prévoir des tests simples (smoke test quotidien) et un message d'erreur clair sur Telegram.
- Rester léger sur la fréquence des requêtes, s'appuyer sur le cache SQLite.
- Ne jamais commiter `.env`, la base SQLite ni les exports CSV Letterboxd.
