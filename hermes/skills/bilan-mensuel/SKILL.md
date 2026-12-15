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
3. For comparison, call `get_stats` for the month before (`"YYYY-MM"`) and
   `letterboxd-taste.get_taste_profile` for the all-time averages.
4. Reply in French, short enough for a phone screen:

   ```
   📅 Bilan ciné de novembre

   N films (M revisionnages) · moyenne 3,6/5 (vs 3,4 en octobre, 3,63 au total)
   ⏱️ 21 h de film · ❤️ 4 likes
   Notes : ★★★★★ ×2 · ★★★★ ×5 · ★★★ ×3 …
   Top genres : Thriller (4), Drame (3)
   Top réalisateurs : … (only with count ≥ 2)
   🏆 Meilleurs films : *A* ★★★★★, *B* ★★★★½, *C* ★★★★

   Résumé perso : 3–4 phrases (tendances du mois, écarts avec ses goûts habituels,
   coup de cœur), basées uniquement sur ces données.
   ```

   If the month has no viewings, say so in one line. Never invent data.
