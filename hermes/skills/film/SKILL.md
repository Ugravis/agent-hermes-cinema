---
name: film
description: Sheet of one film with its poster, what critics say, and the user's own history and likely taste for it. Use for "/film <title>" or when the user asks about a specific film ("parle-moi de…", "c'est bien … ?").
---

# Film

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.
Your final response **is** the message the user reads: output the message itself and nothing
else. No preamble, no report on what you did, and never write it to a file. Only call the tools
named below.

The title is the text after `/film`, possibly with a year ("Dune 1984"). If there is none, ask
which film in one line and stop.

1. Call `mcp__cinema_catalog__film_sheet` with the `title` (and `year` if given). If `found` is
   false, say so in one line, suggest checking the spelling or adding the year, and stop.
2. Call `mcp__cinema_catalog__reviews` with the sheet's title and year (skip silently if `found` is
   false), and `mcp__letterboxd_taste__get_reviews` to know what the user praises or criticises.
3. Reply:

   ```
   ![Titre](poster)

   ## 🎬 Titre (année)

   *Réalisateur* · genres · 2 h 05
   Avec Acteur, Acteur, Acteur

   Synopsis en 2 phrases, sans spoiler.

   **Critiques** : presse 4,1/5 · spectateurs 4,6/5 · TMDB 8,1/10
   Une phrase qui résume les avis.

   **Pour toi** : …

   [Plus d'infos sur Letterboxd](url)
   ```

   - The first line sends the poster as a photo: copy the `poster` URL exactly, and drop the
     line if it is null.
   - **Pour toi**, if `personal.watched`: their rating, date and ❤️, and a quote of their own
     review after `>` when there is one. Otherwise: 1–2 sentences on whether they should like
     it, from `pre_score`, `known_directors` and their written reviews; say if it is already on
     their watchlist.
   - If `alternatives` has a film with the same title, end with
     `*Tu pensais à une autre version ?*` and the links with their years.
   - Never invent ratings, opinions or facts.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
