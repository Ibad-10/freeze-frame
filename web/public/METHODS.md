# How the numbers are calculated

Every number in Freeze Frame comes from data or from a model run. This page says how each one is worked out, which published method it follows, and how we checked it. The checks are scripts in `analytics/`, and `analytics/test_validation.py` fails if any published result drifts. Positions are in metres on a 105 x 68 m pitch. The tracking match is Metrica Sports' public Sample Game 1, which is anonymised, so players are "#P8" and so on.

## Speed

Speed is how far a player moved between two tracking frames divided by the time between them. Raw tracking jitters, so we drop any jump faster than 12 m/s (nobody runs that fast) and average over 7 frames, about a quarter of a second. Laurie Shaw's Friends of Tracking code (LaurieOnTracking, `Metrica_Velocities.py`) does the same with a Savitzky-Golay filter of the same width and the same 12 m/s cut. We recomputed speed his way from the raw files, and distances from the two methods agree to within 0.1% (see Distance).

## Distance covered

Distance is speed times time, added up frame by frame (25 frames a second) inside each 5-minute window. To check it we parsed the raw Metrica files a second way, with the open-source kloppy library, and used Shaw's speed filter. For three full-match players (#P3, #P8, #P23; 66 five-minute windows) our totals are 0.08% off that independent figure (33,709 m against 33,683 m). The median window differs by 0.02%. Script: `phys_check.py`.

## High-speed running (HSR)

HSR is the distance covered above 5.5 m/s (19.8 km/h). That is the lower edge of the high-speed band the Premier League's tracking provider uses. Against the independent calculation our HSR is 0.45% off over the same 66 windows (2,735 m against 2,723 m).

## Sprints

A sprint is a run above 7 m/s (25.2 km/h) that lasts at least one second. It counts in the 5-minute window where it starts. Thresholds of 25.2 km/h for 0.5 to 1 s are common in sports science; we use the stricter 1 s. Our match file gives 46 sprints for the three test players, the same as the independent calculation, and every window matches. The check also caught a bug: the Player Monitor's live query counted every moment a player went past 7 m/s, however short, which gave #P8 155 "sprints" instead of 20. The fix, tested on ClickHouse, has gone to the API (`api_series_check.py`).

## Fatigue: HSR against his own first 15 minutes

The fatigue figure compares a player's high-speed running in the latest completed 5 minutes with his own average over the first 15 minutes: `pct_vs_first15 = (last 5-min HSR / first-15 average - 1) x 100`. Comparing a player with himself is the accepted approach, because a centre-back and a winger run very different amounts. It has a known weakness: a team that spends five minutes defending deep, or a long injury stoppage, also lowers the number. The fix is to count only minutes when the ball is in play. That fix is listed in the maths audit and isn't built yet, so treat this figure as a prompt to look closer, not a verdict.

## Load spike

The load spike is the last 5 minutes of HSR divided by the player's average 5 minutes so far this match. From 1.3 we show "elevated" and from 1.5 "high". It is a within-match ratio. Sports science has a measure called the acute:chronic workload ratio, which compares weeks of training and is disputed (Impellizzeri et al., 2020), so we don't use that name for ours. The label always reads "Load risk from tracking, not a medical assessment". Nothing here predicts injury.

## Fatigue forecast (next 15 minutes)

To forecast, we fit a straight-line trend to the player's completed 5-minute HSR windows, then simulate the next three windows 2,000 times: the trend plus a randomly drawn leftover, meaning how far one of his real windows sat from the trend. We show the 10th, 50th and 90th percentiles of those simulations. The version on Modal draws the leftovers in pairs of neighbouring windows, and allows for uncertainty in the trend itself. (The model can also scale second-half windows by the team's average second-half drop, but the app sends one player at a time, so that is not applied.) The app shows the first version straight away and switches to the Modal one when it is ready. "Below 80% at minute X" is the first future window where the median drops under 80% of his first-15 baseline. It is a projection of his own numbers, shown as a band. This one has no independent check: there's no public ground truth for "how much would he have run".

## Involvement index (StatsBomb matches)

StatsBomb's free data has events but no tracking, so for those matches we can't measure running. Instead, for each player and 5-minute window, we count pressures, duels, carries, carry metres and passes, turn each count into a z-score (how unusual it is compared with every player-window in the match), and add the five together. It shows how involved a player is, not how hard he is working physically, and it is labelled "involvement".

## Positions in StatsBomb matches

StatsBomb's 360 data gives a snapshot of visible players at each event, not continuous tracking. We join those snapshots into moving positions by matching players between snapshots (the Hungarian algorithm) and drawing straight lines in between. These are labelled "reconstructed positions", their speed is left blank on purpose, and line gaps are only measured from players who were actually visible.

## Pitch control

Pitch control is the chance that a team would win the ball if it were played to a given spot now. We follow William Spearman's model (MIT Sloan Sports Analytics Conference, 2018), the version Shaw published as `Metrica_PitchControl.py`. Each player keeps going for 0.7 s (reaction time), then runs straight at 5 m/s. Arrival time is uncertain (spread 0.45 s), the ball travels at 15 m/s, and once a player is there he gains control at a rate of 4.3 per second. Shaw lets the defending goalkeeper claim the ball three times as fast, because keepers can use their hands. We ran Shaw's code and ours on the same 20 Metrica moments over our 21 x 14 grid. With identical inputs they differ by 0.003 on average per cell (largest 0.046). Our target was under 0.05. Before we added the keeper factor, the worst cell was 0.24 off, right next to the keeper, so that patch has gone to the model service. End to end, using the app's own 10 Hz data and speed estimate against Shaw's code on the raw 25 Hz files, the average difference is 0.007. Script: `pc_check.py`.

## Expected goals (xG)

xG is the chance that a shot from a given spot goes in. We fitted a logistic regression on 5,388 open-play shots from StatsBomb's free data (World Cups 2018 and 2022, Euros 2020 and 2024). The inputs are distance to the goal centre, the angle the goal mouth makes from the shot spot, and whether the shot was a header or used another body part. The fitted formula for a foot shot is `xG = 1 / (1 + exp(-(-1.534 + 1.558 x angle - 0.101 x distance)))`, with the angle in radians and the distance in metres. A header takes 1.20 off that logit. To test it fairly we fitted on three tournaments and scored the 2022 World Cup, which the fit never saw. On those 1,382 shots it ranks goals above misses 78.4% of the time (AUC 0.784), with a Brier score of 0.085. StatsBomb's own xG, which also knows about defenders, the keeper and the type of pass, scores AUC 0.817 and Brier 0.077 on the same shots. The hand-set formula we used before scored 0.757. For real StatsBomb shots we show StatsBomb's own xG. Script: `xg_fit.py`, coefficients in `xg_coef.json`.

## What-if: change in the chance of conceding

When you drag a defender, the model service on Modal plays out the next 10 seconds 10,000 times from the frozen moment: attackers run, dribble, pass (weighted by pitch control) and shoot (weighted by xG), and defenders press, cover and tackle. It does this twice, once with the defender where he was and once where you put him. Both runs use the same random numbers, so the only thing that differs between "before" and "after" is your move. The behaviour rules (tackle chance 0.35 when close, pass and shot rates, run noise) are set by hand, so the absolute percentage is a model estimate, not a fact. The number to read is the change, shown with a 95% interval across 20 batches of 500 futures. We checked the pairing: a "move" that leaves the defender where he is gives a change of exactly zero in every simulated future, and pairing makes the interval 10% to 65% narrower than independent runs would. On one real moment, at 35:46, five seconds before a home shot, moving the defender furthest from the ball onto it cuts the chance by 4.9 points (95% interval 4.7 to 5.1) in our local check. Script: `whatif_check.py`.

## What we can't claim

The tracking match is a single public sample game with anonymised players. The fatigue and load figures describe what the tracking shows, not how a player feels, and none of them predicts injury. The what-if's behaviour rules are assumptions, which is why we only report the change they produce and its interval.
