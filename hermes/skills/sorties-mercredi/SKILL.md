---
name: sorties-mercredi
description: Weekly digest of new films in French theaters matching the user's tastes, with showtimes at their local CGR. Use for the Wednesday cron job, or when the user asks what is out in theaters this week ("sorties", "au cinéma cette semaine").
---

# Sorties du mercredi

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.
Your final response **is** the message the user reads: output the message itself and nothing
else. No preamble, no report on what you did, and never write it to a file. Only call the tools
named below.

1. Call `mcp__cinema_catalog__releases_this_week` (default `showtime_days` 3) and
   `mcp__letterboxd_taste__get_reviews` (what the user wrote about films they saw).
2. Select **3 to 6 films** from `releases`, in this priority:
   - films with `in_watchlist: true` (always include them);
   - then the best `pre_score.score`, favouring `known_directors`,
     `matching_favourite_genres`, films close to what the user praises in their reviews, and
     films that have `local_showtimes`.
   Skip sport events, concerts and other non-films. Ignore `rereleases` unless one is on
   the watchlist or by a known director.
3. Optionally call `mcp__cinema_catalog__reviews` for the 2–3 top picks to add one line on what
   critics say (skip if the tool is unavailable or there are no reviews yet).
4. Reply:

   ```
   ## 🎟️ Sorties du mercredi 16 décembre

   **[Titre](url)**
   *Réalisateur · genre*
   **Pour toi** : pourquoi en une phrase (genres favoris, réalisateur connu, watchlist, avis).
   **Critiques** : presse 3,4/5 · spectateurs 4,1/5
   📍 **CGR** : mer 14:00, 20:30 · jeu 18:00 VOST
   ```

   Drop the critics line without ratings. Write "pas au CGR pour l'instant" without showtimes.
   Keep at most 3 times per day, prefer evening times and mention VOST when available.
   Base every claim only on tool fields; never invent ratings, times or facts.
5. End with one line, `**Aussi en salle** : …`, listing the other notable releases (linked).

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
