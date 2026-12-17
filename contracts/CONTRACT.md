# API contract (frontend ⇄ backend). Version 1, 17 Dec 2026

All positions are in **pitch metres**: x from 0 to 105, left to right; y from 0 to 68, top to bottom. The home team attacks to the right in both halves (the backend flips the second half). Times are match seconds from kick-off (`t`). The clock string is "MM:SS".
Player ids look like `"#P<n>"`, and the ball is `"#B"`. Drawings refer to players and the ball **only by these ids**, never by name or position alone.

Mock files for each endpoint are in `contracts/mock/`. Until the API is live, the frontend reads them through `VITE_API_URL=mock`.

## GET /api/match → `mock/match.json`
`{ match_id, title, home:{name, short, color}, away:{...}, source: "video"|"statsbomb"|"metrica", is_replay: true, duration_s, moments_index:[{moment_id, t, kind, title}] }`

## GET /api/stream?from=<t>&speed=<1|4|16> → Server-Sent Events
- Event `frame`, at 10 Hz (`mock/frames.json` is an array of these):
  `{ t, clock, period, score:{home,away}, ball:{x,y}, players:[{id, name, num, team:"home"|"away", x, y, speed, visible:true}] }`
  `visible: false` means the player's position was estimated, not seen. Draw them faded.
- Event `moment`, when the detector fires: the same JSON as GET /api/moment/{id}. On receiving it, the frontend freezes the playback.
- Event `insight`, a short live pundit line from the vLLM model: `{ t, text, refs:["#P4"] }`

## GET /api/moment/{id} → `mock/moment.json`
```
{ moment_id, t, kind: "rest_defence"|"line_gap"|"counter_press"|"line_break"|"transition"|"fatigue",
  title, freeze_frame:{...frame},
  beats:[ { beat:1, say:"...", audio_url?:string, word_times?:[{word, start_s}],
            draw:[ { type:"ring"|"spotlight"|"link"|"run_arrow"|"pass_arrow"|"ghost_run"|"zone"|"line"|"countdown"|"badge"|"what_if",
                     refs:["#P4","#P5"], label?: "11.4 m", points?: [[x,y],...], color?: "danger"|"safe"|"neutral",
                     why_id:"w_..." } ] } ],
  chips:["What if #P5 stepped across?"], trace_url, verified:true }
```

## POST /api/whatif → `mock/whatif.json`
Request: `{ moment_id, moves:[{id:"#P5", x, y}] }`, where x and y are the new position in metres.
Response: `{ n_rollouts, containers, gpu:"L4", ms, before:{p_concede, control:{w, h, cells:[...]}}, after:{p_concede, control:{...}}, say, trace_url }`
- `control.cells` has w×h values from 0 to 1: the home team's chance of controlling each cell, row-major, starting top-left.
- `p_concede` is the chance of conceding in the next 10 s, from 0 to 1.

## GET /api/load → `mock/load.json`
`{ window_min:5, metric:"load index", players:[{id, name, team, series:[...per 5-min], baseline, now, pct_change, red_zone:bool, note}] }`

## POST /api/ask → `mock/ask.json`
Request: `{ question, t }`
Response: `{ answer, code, sandbox:{ms, exit_code}, rows:[...], draw:[...same draw objects], trace_url }`

## GET /api/why/{why_id} → `mock/why.json`
`{ why_id, claim, refs, sql, computed, claimed, tolerance, verified:bool, model, langfuse_url }`

## GET /api/video → `mock/video.json` (the video panel)
`{ clip_url, fps, gpu_containers, frames_processed, ms, rows_url, status:"done"|"running", overlay_frames:[{frame, players:[{track_id, team, px, py, x, y}]}] }`
- `px` and `py` are image pixels, for drawing rings on the video.
- `x` and `y` are metres, for the radar.

## GET /api/player/{id}?t=<match seconds> → `mock/player.json` (v1.1, the Player Monitor)
Opens when a fan clicks or taps any player. Values use only data up to `t` (no peeking ahead).
```
{ id, name, num, team, position, minutes_on, t,
  live:   { speed_kmh, top_speed_kmh, distance_m, hsr_m, sprints, pressures, duels, passes },   // from frames/events up to t
  series: [{ minute_start, distance_m, hsr_m, sprints, load_index }],                            // load_5min up to t
  fatigue:{ index, baseline_first15, pct_vs_first15, trend:"rising"|"stable"|"falling",
            explain },                          // explain = one sentence built from the numbers, verifier-checked
  load_risk:{ level:"low"|"elevated"|"high", acute_chronic, sprint_density, reasons:[str],
              label:"Load risk from tracking, not a medical assessment" },
  forecast:{ horizon_min:15, metric:"hsr_m per 5 min", p10:[..3], p50:[..3], p90:[..3],
             below_80pct_at_min: number|null, n_sims, gpu:{containers, ms}, method },
  suggestion: str|null,                         // e.g. "Sub window: about minute 72", only when the forecast supports it
  why_id, trace_url }
```
- `acute_chronic` = last 5-minute load ÷ mean 5-minute load so far. `elevated` from 1.3, `high` from 1.5, or from 3+ sprints inside 60 s.
- Forecast = Monte Carlo on Modal: resample the player's own 5-minute windows, with the drift fitted from their series and the team-wide second-half drop. 2,000 sims per player. Show the band; never one confident number.
