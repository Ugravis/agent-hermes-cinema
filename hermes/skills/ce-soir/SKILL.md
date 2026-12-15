---
name: ce-soir
description: Recommend 5 films to watch tonight from the user's Letterboxd watchlist. Use when the user says "ce soir", asks what to watch tonight, or wants a film suggestion.
---

# Ce soir

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.
Your final response **is** the message the user reads: output the message itself and nothing
else. No preamble, no report on what you did, and never write it to a file. Only call the tools
named below.

1. Call `mcp__cinema_catalog__tonight_candidates` (default limit 15): watchlist films, already
   pre-scored.
2. Call `mcp__letterboxd_taste__get_reviews`: what the user wrote about films they saw. Look for what
   they praise or criticise (pace, acting, staging, tone…).
3. If the user gave a constraint (mood, genre, max duration, "court", "léger"…), apply it
   first. Then choose **5 films** by combining `pre_score.score` with what their reviews say:
   a lower score can win when the film fits what they praise. Keep variety: not 5 films of the
   same genre or director. If fewer are available, say so and list them all.
4. For each pick, call `mcp__cinema_catalog__reviews` with its title and year, and keep the gist of
   press and spectator opinions in a few words (skip silently if `found` is false).
5. Reply:

   ```
   ## 🍿 Ce soir

   **1. [Titre](url)** (année) · 2 h 05
   *Réalisateur · genre*
   Une phrase de synopsis, sans spoiler.
   **Pour toi** : une phrase sur pourquoi ça lui correspond.
   **Critiques** : presse 4,1/5, « virtuose et tendu » · spectateurs 4,6/5
   ```

   Base "Pour toi" only on tool fields (`matching_favourite_genres`, `known_directors`,
   `tmdb_rating`, `added_to_watchlist`) and the user's written reviews; name the film when you
   refer to one of their reviews. Never invent ratings or facts.
6. Only if `streaming` is true: add the `platforms` after the duration and end with
   `Données streaming : JustWatch`. If it is false, availability is unknown: do not mention
   platforms, and if the user asks for one, say that streaming data is disabled for now.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
