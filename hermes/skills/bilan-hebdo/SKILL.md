---
name: bilan-hebdo
description: Weekly film recap of the user's Letterboxd diary (films watched, ratings, stats, a personal summary). Use for the Sunday cron job or when the user asks for their week in films ("bilan de la semaine").
---

# Bilan hebdo

Always deliver a message, even when there is nothing to report: never answer `[SILENT]`.
Write everything in French.

1. Call `letterboxd-taste.refresh_from_rss` so the latest diary entries are in.
2. Call `letterboxd-taste.get_stats` with `period: "this_week"` (Monday to today; use
   `"last_week"` if the user asks about the previous week, or if today is Monday).
3. Call `letterboxd-taste.get_diary` with `date_from`/`date_to` set to the `period` bounds.
4. If `viewings` is 0, reply with one friendly French line saying no film was logged
   this week (no stats), and stop.
5. Reply:

   ```
   ## 🎞️ Ta semaine ciné (8–14 déc.)

   **[Titre](url)** (année) · ★★★★½ ❤️ (🔁 if rewatch)
   > court extrait de son commentaire (`review`), if any

   **En chiffres**
   • N films · 6 h 40
   • Moyenne : 3,8/5
   • Genre : … · Réalisateur : … (only if count ≥ 2)

   **Résumé perso**
   2–3 phrases sur la semaine (coup de cœur, déception, tendance), en t'appuyant sur les
   notes et sur ce qu'il a écrit dans ses commentaires (`review`).
   ```

   Runtime is `runtime_minutes`. Quote reviews word for word.
   Use only tool data: never invent films, ratings or opinions the user did not express.

## Format

Write standard Markdown; Hermes converts it for Telegram. Keep it short enough for a phone
screen, with a blank line between blocks.

- Link every film to its `url`, bold outside the link: `**[Titre](url)**`, never
  `[**Titre**](url)`. Without a `url`, write `**Titre**`.
- Use `##` for the message title, `**…**` for labels, `*…*` for asides, `>` for quotes and
  `•` for bullets. No `-` bullets, tables, `---` or nested lists: Telegram shows them raw.
- Stars: ★ per point, ½ for half points. Durations: `2 h 05`.
