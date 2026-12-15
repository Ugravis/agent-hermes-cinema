---
name: ce-soir
description: Recommend 5 films to stream tonight from the user's Letterboxd watchlist. Use when the user says "ce soir", asks what to watch tonight, or wants a film suggestion on streaming.
---

# Ce soir

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.

1. Call `cinema-catalog.tonight_candidates` (default limit 15). Candidates are already
   filtered (watchlist, available on the user's subscriptions in France) and pre-scored.
2. If the user gave a constraint (mood, genre, max duration, platform, "court", "léger"…),
   apply it first. Otherwise start from the highest `pre_score.score`, but keep variety:
   not 5 films of the same genre or director.
3. Pick **5 films**. If fewer are available, say so and list them all.
4. For each pick, call `cinema-catalog.reviews` with its title and year, and keep the gist
   of press and spectator opinions in a few words (skip silently if `found` is false).
5. Reply in French, short enough for a phone screen. For each film:

   ```
   🎬 *Titre* (année) · durée · Plateforme
   Une phrase sur pourquoi ça lui correspond (genres favoris, réalisateur qu'il aime, note TMDB).
   Une phrase de synopsis, sans spoiler.
   Critiques : presse 4,1/5, « virtuose et tendu » ; spectateurs 4,6/5.
   ```

   Base the "why" only on fields from the tool (`matching_favourite_genres`,
   `known_directors`, `tmdb_rating`, `added_to_watchlist`). Never invent ratings or facts.
6. End with the line: `Données streaming : JustWatch`.

Format durations as `2 h 05`. If `available` is 0, say nothing on the watchlist is
streamable tonight on the user's platforms.
