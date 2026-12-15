---
name: bilan-annuel
description: Yearly film recap of the user's Letterboxd diary (totals, month by month, top genres and directors, best and worst films, a personal summary). Use for the cron job on January 1st or when the user asks for a yearly recap ("bilan de l'année", "bilan annuel", "bilan 2025").
---

# Bilan annuel

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.

1. Call `letterboxd-taste.refresh_from_rss`.
2. Call `letterboxd-taste.get_stats` with the year the user names (`"2025"`). Otherwise use
   `"last_year"` in January and `"this_year"` the rest of the year (then say it is the year
   so far). If `viewings` is 0, say so in one line and stop.
3. For comparison, call `get_stats` for the year before (`"YYYY"`); skip the comparison if it
   has no viewings.
4. Call `letterboxd-taste.get_reviews` with `date_from`/`date_to` set to the `period` bounds
   and `limit: 100`.
5. Reply:

   ```
   ## 🎆 Ton année ciné 2026

   **En chiffres**
   • N films (M revisionnages) · 142 h, soit 6 jours
   • Moyenne : 3,6/5 (3,4 en 2025)
   • ❤️ 12 likes
   • Notes : ★★★★★ ×6 · ★★★★ ×21 · ★★★ ×15 …

   **Mois par mois**
   • Le plus cinéphile : mars (12 films)
   • Le mieux noté : juin (4,2/5) (months with at least 3 viewings, from `by_month`)

   **Tes goûts de l'année**
   • Genres : Thriller (24), Drame (18), Comédie (9)
   • Réalisateurs : … (only with count ≥ 2)

   **🏆 Top 5**
   1. **[A](url)** ★★★★★
   > court extrait de son commentaire, if any

   **💔 Déception** : **[Z](url)** ★½ (lowest of `worst_rated`, only if below 3)

   **Résumé perso**
   4–5 phrases : ce qui a marqué l'année, ce qu'il a aimé ou reproché aux films dans ses
   commentaires, évolution par rapport à l'année d'avant.
   ```

   Drop `Mois par mois` when `by_month` is absent. Quote reviews word for word. Never invent
   data.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
