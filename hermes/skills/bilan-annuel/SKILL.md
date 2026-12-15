---
name: bilan-annuel
description: Yearly film recap of the user's Letterboxd diary (totals, month by month, top genres and directors, best and worst films, a personal summary). Use for the cron job on January 1st or when the user asks for a yearly recap ("bilan de l'année", "bilan annuel", "bilan 2025").
---

# Bilan annuel

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.
Your final response **is** the message the user reads: output the message itself and nothing
else. No preamble, no report on what you did, and never write it to a file. Only call the tools
named below.

1. Call `mcp__letterboxd_taste__refresh_from_rss`.
2. Call `mcp__letterboxd_taste__get_stats` with `period` set to the year the user names
   (`period: "2025"`). Otherwise use `period: "last_year"` in January and
   `period: "this_year"` the rest of the year (then say it is the year
   so far). If `viewings` is 0, say so in one line and stop.
3. For comparison, call `mcp__letterboxd_taste__get_stats` with `period: "YYYY"` for the year before; skip the comparison if it
   has no viewings.
4. Call `mcp__letterboxd_taste__get_reviews` with `date_from`/`date_to` set to the `period` bounds
   and `limit: 100`.
5. Reply with this layout, replacing every `{…}` with tool data:

   ```
   ## 🎆 Ton année ciné {année}

   **En chiffres**
   • {films} films ({rewatches} revisionnages) · {runtime}
   • Moyenne : {average_rating}/5 ({moyenne de l'année d'avant} en {année d'avant})
   • ❤️ {liked} likes
   • Notes : {rating_stars}

   **Mois par mois**
   • Le plus cinéphile : {busiest_month} ({viewings} films)
   • Le mieux noté : {best_rated_month} ({average_rating}/5)

   **Tes goûts de l'année**
   • Genres : {les 3 premiers top_genres, avec leur nombre}
   • Réalisateurs : {top_directors, avec leur nombre}

   **🏆 Top 5**
   1. **[{title}]({url})** {stars}
   > {court extrait de review}

   **💔 Déception** : **[{title}]({url})** {stars}

   **Résumé perso**
   {4–5 phrases}
   ```

   - Copy figures and `stars` from the tool without recomputing them. Write months in French.
   - Top 5 is `best_rated`. Quote at most one sentence of `review`, word for word; no quote
     line when it is null.
   - Déception is the first of `worst_rated`; drop the line if its rating is 3 or more.
   - Directors: only those with a count of 2 or more; drop the line if there is none.
   - Drop `Mois par mois` when `by_month` is absent, and its second line when
     `best_rated_month` is null.
   - Résumé perso: talk to the user (« tu »). Do not repeat the figures above. Say what they
     loved or criticised according to their written reviews, what links their favourites, and
     how the year differs from the one before. Never invent data.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
