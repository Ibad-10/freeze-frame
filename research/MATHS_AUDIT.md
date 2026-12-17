# Maths audit (orchestrator, 17 Dec, 16:30)

How each number in Moment Machine is calculated, checked against published methods and open-source reference code.

## Correct as built

| Metric | Our method | Reference | Verdict |
|---|---|---|---|
| Speed | Finite difference, drop jumps > 12 m/s, 7-frame centred mean (Metrica 25 fps) | Shaw, LaurieOnTracking `calc_player_velocities`: Savitzky-Golay window 7, polyorder 1, maxspeed 12 | Equivalent (polyorder 1 on velocity is close to a moving mean) |
| High-speed running | Distance at > 5.5 m/s (19.8 km/h) | Premier League / Second Spectrum band 19.8–25.2 km/h | Standard |
| Sprint | Run > 7 m/s (25.2 km/h) lasting at least 1 s | Common: > 25.2 km/h for 0.5–1 s | Standard. Say "≥ 1 s" in the Why drawer |
| Pitch control | Spearman (2018) time-to-intercept with logistic arrival, exponential control integration | Shaw `Metrica_PitchControl.py`: vmax 5, reaction 0.7, tti_sigma 0.45, lambda 4.3, ball 15 m/s | Parameters match exactly |
| Fatigue baseline | Per-minute distance and HSR vs the player's own first 15 minutes | Within-player comparison is the accepted approach | Fine, with caveats below |

## Fix

1. **Goalkeeper control rate.** Shaw sets `lambda_gk = 3 × lambda_def`, because keepers can catch the ball. We use one lambda for everyone. Add the keeper factor when the keeper's id is known.
2. **xG coefficients are made up.** `xg()` says "illustrative; not fitted". Fit a logistic xG (distance, angle, header, body part) on **StatsBomb open data shots** (thousands of free shots). Ship the coefficients and the AUC/Brier score. For real StatsBomb shots, show `shot_statsbomb_xg` directly.
3. **The what-if rollout uses hand-set behaviour constants**: tackle 0.35, pass probability, the 0.6 m noise. Fine for a demo, but:
   - Use **common random numbers** (the same seed) for "before" and "after" the drag, so the difference is the defender's move, not noise. Report the difference with a 95% interval across batches.
   - Show it as **"change in chance of conceding (model estimate)"**. Never call the absolute probability a fact.
   - Optional value surface: Shaw's open **EPV grid** (`EPV_grid.csv`, 50×32) instead of xG-only value.
4. **The StatsBomb load index is an event-workload index** (z-scores of pressures, duels, carries and passes), not physical load. Label it "involvement". Physical fatigue (distance, HSR, sprints) only comes from tracking (Metrica, SoccerTrack).
5. **StatsBomb "frames" are reconstructed** from 360 freeze frames (Hungarian matching plus interpolation), not measured tracking. Speed is correctly NULL. The UI must label them "reconstructed positions", and the moment SQL must use `visible = true` rows for geometry claims (line gaps).
6. **Fatigue confounders.** Distance per minute drops when the ball is out of play or the game state changes. Normalise per **ball-in-play minute** (Metrica events give dead-ball spans) and show the confidence band.
7. **"acute_chronic" in the Player Monitor contract** is not the sports-science ACWR, which is measured over weeks and is disputed (Impellizzeri et al., 2020). Rename it in the UI to "load spike: last 5 min vs match average". The "not a medical assessment" label stays.

## Open-source tools worth using (all free)

| Tool | Use for us |
|---|---|
| **kloppy** (installed) | Load and standardise Metrica, StatsBomb and SkillCorner into one coordinate system; cross-check our parsers |
| **LaurieOnTracking** (Friends of Tracking) | Reference pitch control and EPV grid; numeric cross-check of our torch pitch control |
| **socceraction** | VAEP and xT (Karun Singh's expected-threat grid) for valuing passes and carries in the moments |
| **mplsoccer** | Quick validation plots (pitch control heatmaps, pass networks) for the README and the backup video |
| **floodlight / databallpy** | Alternative tracking-plus-event sync and physical metrics; a cross-check for distance and HSR |
| **StatsBomb open data** | Thousands of shots to fit xG; `shot_statsbomb_xg` as ground truth |
| **SoccerTrack v2 MOT truth** | Tracking accuracy (recall, precision, ID switches); the video agent's `eval_mot.py` |
