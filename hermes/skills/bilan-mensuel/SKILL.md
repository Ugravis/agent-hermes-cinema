---
name: bilan-mensuel
description: Monthly film recap with statistics (count, average rating, rating distribution, top genres and directors, best films) and a personal summary. Use for the cron job on the 1st of the month or when the user asks for a monthly recap ("bilan du mois").
---

# Bilan mensuel

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.

1. Call `letterboxd-taste.refresh_from_rss`.
2. Call `letterboxd-taste.get_stats` with `period: "last_month"` (on the 1st, the month
   that just ended; use `"this_month"` or `"YYYY-MM"` if the user names another month).
   If `viewings` is 0, say so in one line and stop.
3. For comparison, call `get_stats` for the month before (`"YYYY-MM"`) and
   `letterboxd-taste.get_taste_profile` for the all-time averages.
4. Call `letterboxd-taste.get_reviews` with `date_from`/`date_to` set to the `period` bounds.
5. Reply:

   ```
   ## 📅 Bilan ciné de novembre

   **En chiffres**
   • N films (M revisionnages) · 21 h
   • Moyenne : 3,6/5 (3,4 en octobre, 3,63 au total)
   • ❤️ 4 likes
   • Notes : ★★★★★ ×2 · ★★★★ ×5 · ★★★ ×3 …

   **Tes goûts du mois**
   • Genres : Thriller (4), Drame (3)
   • Réalisateurs : … (only with count ≥ 2)

   **🏆 Meilleurs films**
   • **[A](url)** ★★★★★
   • **[B](url)** ★★★★½

   **Résumé perso**
   3–4 phrases (tendances du mois, écarts avec ses goûts habituels, coup de cœur), basées sur
   ces données et sur ce qu'il a écrit dans ses commentaires.
   ```

   Never invent data.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
