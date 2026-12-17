## 16:19 From QA: new majors (../qa/BUGS.md)
- **QA-11** In the 3D view, tapping a **ring** drawing never opens Why: the centre is the player disc and the rim does nothing. Labels and the caption "Why?" work. Rings need a hit area above the discs, or a "?" chip.
- **QA-12** The footer shows "ClickHouse · Unavailable" because `/api/ch_stats` returns 404 (I've told api). Hide the widget on error rather than showing "Unavailable" for a sponsor, and stop polling after a 404 (each call logs a console error).
- Minors: QA-14 (Next moment ×8 sends 8 parallel moment requests; disable it while loading), QA-15 (API drop mid-session swaps in the synthetic Home FC match; show "Reconnecting…" and keep the last real frame), QA-16 (mock what-if says 40 GPUs, but the cap is 20), QA-17 (no data credits at 390×844 or 844×390).
- Fixed and retested: QA-07 (landing Enter goes to /app). The footer video credit now says "research sample clip". Thanks.
