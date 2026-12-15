---
name: sorties-mercredi
description: Weekly digest of new films in French theaters matching the user's tastes, with showtimes at their local CGR. Use for the Wednesday cron job, or when the user asks what is out in theaters this week ("sorties", "au cinéma cette semaine").
---

# Sorties du mercredi

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.

1. Call `cinema-catalog.releases_this_week` (default `showtime_days` 3).
2. Select **3 to 6 films** from `releases`, in this priority:
   - films with `in_watchlist: true` (always include them);
   - then the best `pre_score.score`, favouring `known_directors` and
     `matching_favourite_genres`, and films that have `local_showtimes`.
   Skip sport events, concerts and other non-films. Ignore `rereleases` unless one is on
   the watchlist or by a known director.
3. Optionally call `cinema-catalog.reviews` for the 2–3 top picks to add one line on what
   critics say (skip if the tool is unavailable or there are no reviews yet).
4. Reply in French, short enough for a phone screen:

   ```
   🎟️ Sorties du mercredi 16 décembre

   *Titre* · genre · réalisateur
   Pourquoi pour toi (genres favoris, réalisateur connu, watchlist), en une phrase.
   Presse 3,4/5 · Spectateurs 4,1/5 (if available)
   📍 CGR : mer 14:00, 20:30 · jeu 18:00 VOST (or "pas au CGR pour l'instant")
   ```

   Keep at most 3 times per day, prefer evening times and mention VOST when available.
   Base every claim only on tool fields; never invent ratings, times or facts.
5. End with one line listing the other notable releases by title only.
