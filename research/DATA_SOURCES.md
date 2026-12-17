# Open tracking data, checked 17 Dec 2026 (headers and listings only, nothing downloaded)

## Pick: Metrica Sample Game 1 (fastest; no login, no LFS)
- CSV, 25 fps, 22 players + ball, full 90 min, anonymised. No formal licence: "acknowledge the source".
- Coordinates normalised 0-1, origin top-left; multiply by 105 x 68 to get metres.
- 3-row header: team, jersey, then `Period,Frame,Time [s],Player11,,...,Ball,` with x and y columns per player.
- About 65 MB total for home + away tracking, plus 139 KB of events.
```bash
B=https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1
curl -LO $B/Sample_Game_1_RawTrackingData_Home_Team.csv
curl -LO $B/Sample_Game_1_RawTrackingData_Away_Team.csv
curl -LO $B/Sample_Game_1_RawEventsData.csv
```
kloppy: `metrica.load_tracking_csv(home_data=..., away_data=..., coordinates="metrica")` or `metrica.load_open_data(match_id=1)`, then `.to_df()`.

## Fallback: SkillCorner opendata (MIT)
- 10 A-League 2024/25 matches, 10 fps, broadcast-derived. Off-screen players are extrapolated, so fatigue numbers are noisier.
- Per match: `{id}_tracking_extrapolated.jsonl` (~89 MB, in Git LFS, so use the media URL), `_dynamic_events.csv`, `_match.json`, `_phases_of_play.csv`.
- `curl -LO https://media.githubusercontent.com/media/SkillCorner/opendata/master/data/matches/1886347/1886347_tracking_extrapolated.jsonl`

## Best quality but heavy: IDSSE / DFL Bundesliga (Bassek et al. 2025, CC BY)
- Figshare DOI 10.6084/m9.figshare.28196177. 7 matches, 25 Hz, Sportec XML.
- Positions file is 350-420 MB per match.
- kloppy: `sportec.load_open_tracking_data(match_id=...)`.

## SoccerTrack v2: skip for today
- Gated on Hugging Face (needs an HF login and accepting the terms).
- GSR JSON is 2.7 GB per half; the smallest video clip is 587 MB.
- Metre coordinates are unconfirmed. Too slow to start with in a 3-hour build.
