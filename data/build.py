"""Normalise raw match data into data/out/ (Parquet + CSV).

Usage: python build.py [statsbomb] [metrica] [context]   (no args = statsbomb + metrica)

Coordinates everywhere: metres, x 0..105 left->right, y 0..68 top->bottom.
The home team attacks to the right in both halves.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).parent
RAW = HERE / "raw"
OUT = HERE / "out"
OUT.mkdir(exist_ok=True)

L, W = 105.0, 68.0
HZ = 10


def save(df: pd.DataFrame, name: str):
    df.to_parquet(OUT / f"{name}.parquet", index=False)
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"wrote {name}: {len(df):,} rows, cols={list(df.columns)}")


# --------------------------------------------------------------------------- StatsBomb
SB_TO_M_X, SB_TO_M_Y = L / 120.0, W / 80.0

# Rough role prior (StatsBomb position id -> x, y on the 120x80 pitch, team attacking right).
# Only used to seed a player's position before StatsBomb shows him for the first time.
POS_PRIOR = {
    1: (5, 40), 2: (35, 70), 3: (30, 52), 4: (30, 40), 5: (30, 28), 6: (35, 10), 7: (45, 72), 8: (45, 8),
    9: (48, 50), 10: (45, 40), 11: (48, 30), 12: (60, 70), 13: (58, 50), 14: (58, 40), 15: (58, 30),
    16: (60, 10), 17: (75, 68), 18: (72, 52), 19: (72, 40), 20: (72, 28), 21: (75, 12), 22: (88, 48),
    23: (90, 40), 24: (88, 32), 25: (82, 40),
}

BALL_TYPES = {"Pass", "Ball Receipt*", "Carry", "Shot", "Dribble", "Clearance", "Ball Recovery", "Interception",
              "Miscontrol", "Goal Keeper", "Dispossessed", "Duel", "50/50", "Block", "Shield", "Foul Won", "Error"}


def ts_seconds(ts: str) -> float:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def sb_xy(loc, flip: bool):
    """StatsBomb [x, y] in the event team's frame -> fixed-frame metres (home attacks right)."""
    if loc is None or (isinstance(loc, float) and np.isnan(loc)):
        return np.nan, np.nan
    x, y = float(loc[0]), float(loc[1])
    if flip:
        x, y = 120.0 - x, 80.0 - y
    return float(np.clip(x * SB_TO_M_X, 0, L)), float(np.clip(y * SB_TO_M_Y, 0, W))


def sb_outcome(e: dict):
    for k in ("pass", "shot", "duel", "dribble", "interception", "ball_receipt", "goalkeeper", "50_50"):
        sub = e.get(k)
        if isinstance(sub, dict) and isinstance(sub.get("outcome"), dict):
            return sub["outcome"]["name"]
    if e["type"]["name"] == "Pass":
        return "Complete"  # StatsBomb leaves outcome empty for completed passes
    return None


def sb_end(e: dict):
    for k in ("pass", "carry", "shot"):
        sub = e.get(k)
        if isinstance(sub, dict) and sub.get("end_location") is not None:
            return sub["end_location"][:2]
    return None


def build_statsbomb():
    match = json.loads((RAW / "sb_final_match.json").read_text("utf-8"))
    mid = match["match_id"]
    home_name, away_name = match["home_team"]["home_team_name"], match["away_team"]["away_team_name"]
    events = json.loads((RAW / f"sb_events_{mid}.json").read_text("utf-8"))
    ff360 = json.loads((RAW / f"sb_three-sixty_{mid}.json").read_text("utf-8"))
    lineups = json.loads((RAW / f"sb_lineups_{mid}.json").read_text("utf-8"))
    side_of_team = {home_name: "home", away_name: "away"}

    # Continuous clock: period offsets = cumulative length of earlier periods (from Half End events).
    period_len = {}
    for e in events:
        if e["type"]["name"] == "Half End":
            period_len[e["period"]] = max(period_len.get(e["period"], 0.0), ts_seconds(e["timestamp"]))
    offset, acc = {}, 0.0
    for p in sorted(period_len):
        offset[p] = acc
        acc += period_len[p]
    duration = acc

    # ---- lineups + stable ids (#P<n>): home starters in Starting XI order, then home subs, then away.
    jersey = {}
    lu_rows = []
    for team in lineups:
        for p in team["lineup"]:
            jersey[p["player_id"]] = p["jersey_number"]
            pos = p["positions"][0]["position"] if p["positions"] else None
            lu_rows.append(dict(team=team["team_name"], player_id=p["player_id"], player_name=p["player_name"],
                                jersey=p["jersey_number"], position=pos))
    lu = pd.DataFrame(lu_rows)

    players = {}  # player_id -> info
    starters = {e["team"]["name"]: e["tactics"]["lineup"] for e in events if e["type"]["name"] == "Starting XI"}
    subs_on = {home_name: [], away_name: []}
    for e in events:
        if e["type"]["name"] == "Substitution":
            subs_on[e["team"]["name"]].append(e["substitution"]["replacement"])
    n = 0
    for team in (home_name, away_name):
        for entry in starters[team]:
            n += 1
            players[entry["player"]["id"]] = dict(id=f"#P{n}", name=entry["player"]["name"],
                                                  num=entry["jersey_number"], side=side_of_team[team],
                                                  pos_id=entry["position"]["id"], on=0.0, off=duration)
        for rep in subs_on[team]:
            n += 1
            players[rep["id"]] = dict(id=f"#P{n}", name=rep["name"], num=jersey.get(rep["id"]),
                                      side=side_of_team[team], pos_id=None, on=None, off=duration)
    lu["id"] = lu["player_id"].map(lambda pid: players[pid]["id"] if pid in players else None)
    lu["team_side"] = lu["team"].map(side_of_team)

    # ---- events table
    ev_rows = []
    for e in events:
        team = e["team"]["name"]
        flip = side_of_team[team] == "away"
        t = offset.get(e["period"], 0.0) + ts_seconds(e["timestamp"])
        x, y = sb_xy(e.get("location"), flip)
        ex, ey = sb_xy(sb_end(e), flip)
        pl = e.get("player") or {}
        pid = pl.get("id")
        ev_rows.append(dict(
            match_id=mid, idx=e["index"], event_id=e["id"], period=e["period"], t=round(t, 3),
            minute=e["minute"], second=e["second"], type=e["type"]["name"], team=team,
            team_side=side_of_team[team], player_id=pid, player_name=pl.get("name"),
            jersey=jersey.get(pid), pid=players[pid]["id"] if pid in players else None,
            x=x, y=y, end_x=ex, end_y=ey, outcome=sb_outcome(e),
            under_pressure=bool(e.get("under_pressure", False)), possession=e["possession"],
            possession_team=e["possession_team"]["name"],
            possession_side=side_of_team.get(e["possession_team"]["name"], ""), duration=e.get("duration"),
            xg=(e.get("shot") or {}).get("statsbomb_xg"),
        ))
        if e["type"]["name"] == "Substitution":
            players[pid]["off"] = t
            players[e["substitution"]["replacement"]["id"]]["on"] = t
            players[e["substitution"]["replacement"]["id"]]["pos_id"] = (e.get("position") or {}).get("id")
    ev = pd.DataFrame(ev_rows).sort_values(["t", "idx"]).reset_index(drop=True)
    ev["jersey"] = ev["jersey"].astype("Int64")
    ev["player_id"] = ev["player_id"].astype("Int64")
    ev_by_uuid = {r.event_id: r for r in ev.itertuples()}
    lu = lu[["team", "team_side", "player_id", "id", "player_name", "jersey", "position"]]

    # ---- 360 freeze frames
    ff_rows = []
    for f in ff360:
        r = ev_by_uuid.get(f["event_uuid"])
        if r is None:
            continue
        flip = r.team_side == "away"
        for p in f["freeze_frame"]:
            x, y = sb_xy(p["location"], flip)
            same = bool(p["teammate"])
            side = r.team_side if same else ("home" if r.team_side == "away" else "away")
            ff_rows.append(dict(match_id=mid, event_idx=r.idx, t=r.t, team=side, teammate=same,
                                actor=bool(p["actor"]), keeper=bool(p["keeper"]), x=x, y=y))
    ff = pd.DataFrame(ff_rows).sort_values(["t", "event_idx"]).reset_index(drop=True)

    # ---- pseudo-tracking: observations from event actors + 360 points matched by Hungarian assignment
    gk = {}
    for pid, p in players.items():
        if p["pos_id"] == 1 and p["on"] == 0.0:
            gk[p["side"]] = pid
    last = {}
    for pid, p in players.items():
        if p["pos_id"] in POS_PRIOR:
            px, py = POS_PRIOR[p["pos_id"]]
            last[pid] = sb_xy((px * 0.5, py), p["side"] == "away")  # own half before kick-off
        else:
            last[pid] = (L / 2, W / 2)
    last_t = {pid: None for pid in players}
    obs = []  # (pid, t, x, y)
    VMAX, SLACK = 9.0, 5.0  # gate: reject a match implying > VMAX m/s since the last sighting (+ SLACK m)

    def plausible(pid, t, x, y):
        if last_t[pid] is None:
            return True
        return np.hypot(x - last[pid][0], y - last[pid][1]) <= SLACK + VMAX * (t - last_t[pid])

    def observe(pid, t, x, y):
        obs.append((pid, t, x, y))
        last[pid] = (x, y)
        last_t[pid] = t

    def on_pitch(side, t):
        return [pid for pid, p in players.items() if p["side"] == side and p["on"] is not None
                and p["on"] <= t < p["off"]]

    ff_by_idx = {k: g for k, g in ff.groupby("event_idx")}
    ff_id = np.full(len(ff), "", dtype=object)  # estimated pseudo-id for each freeze-frame point ("" = unmatched)
    for r in ev.itertuples():
        actor = int(r.player_id) if pd.notna(r.player_id) else None
        g = ff_by_idx.get(r.idx)
        if g is not None:
            for side in ("home", "away"):
                pts = g[g.team == side]
                for k in pts[pts.keeper].itertuples():
                    in_zone = k.x < 40 if side == "home" else k.x > L - 40  # keeper flag sanity check
                    if side in gk and in_zone:
                        observe(gk[side], r.t, k.x, k.y)
                        ff_id[k.Index] = players[gk[side]]["id"]
                    break
                for k in pts[pts.actor].itertuples():
                    if actor in players:
                        ff_id[k.Index] = players[actor]["id"]
                cand = [pid for pid in on_pitch(side, r.t) if pid != gk.get(side) and pid != actor]
                pts = pts[~pts.keeper & ~pts.actor]
                if len(pts) and cand:
                    P = pts[["x", "y"]].to_numpy()
                    C = np.array([last[pid] for pid in cand])
                    shift = np.zeros(2)
                    for _ in range(2):  # pass 2 re-matches after moving predictions by the block's median shift
                        Cs = C + shift
                        cost = np.hypot(P[:, None, 0] - Cs[None, :, 0], P[:, None, 1] - Cs[None, :, 1])
                        ri, ci = linear_sum_assignment(cost)
                        shift = np.median(P[ri] - C[ci], axis=0) if len(ri) >= 3 else shift
                    for i, j in zip(ri, ci):
                        if plausible(cand[j], r.t, P[i, 0], P[i, 1]):
                            observe(cand[j], r.t, P[i, 0], P[i, 1])
                            ff_id[pts.index[i]] = players[cand[j]]["id"]
        if actor in players and not np.isnan(r.x):
            observe(actor, r.t, r.x, r.y)

    ff["id"] = ff_id
    ob = pd.DataFrame(obs, columns=["pid", "t", "x", "y"]).drop_duplicates(["pid", "t"], keep="last")
    grid = np.round(np.arange(0.0, duration + 1e-9, 1.0 / HZ), 1)
    frames = []
    for pid, p in players.items():
        if p["on"] is None:
            continue
        o = ob[ob.pid == pid].sort_values("t")
        gmask = (grid >= p["on"]) & (grid < p["off"])
        gt = grid[gmask]
        if not len(gt):
            continue
        if len(o):
            ot, ox, oy = o.t.to_numpy(), o.x.to_numpy(), o.y.to_numpy()
            x, y = np.interp(gt, ot, ox), np.interp(gt, ot, oy)
            k = np.clip(np.searchsorted(ot, gt), 1, len(ot) - 1) if len(ot) > 1 else np.zeros(len(gt), int)
            near = np.minimum(np.abs(gt - ot[k - 1 if len(ot) > 1 else 0]), np.abs(gt - ot[k]))
            vis = near <= 0.5 / HZ
            # a visible grid row takes the observed position (nearest observation), not the interpolation
            idx_near = np.where(np.abs(gt - ot[np.maximum(k - 1, 0)]) <= np.abs(gt - ot[k]), np.maximum(k - 1, 0), k)
            x = np.where(vis, ox[idx_near], x)
            y = np.where(vis, oy[idx_near], y)
        else:
            x = np.full(len(gt), last[pid][0]); y = np.full(len(gt), last[pid][1]); vis = np.zeros(len(gt), bool)
        frames.append(pd.DataFrame(dict(match_id=mid, t=gt, period=np.where(gt < offset.get(2, np.inf), 1, 2),
                                        id=p["id"], name=p["name"], num=p["num"], team=p["side"],
                                        x=np.round(x, 2), y=np.round(y, 2), visible=vis)))
    fr = pd.concat(frames).sort_values(["t", "team", "id"]).reset_index(drop=True)
    fr["num"] = fr["num"].astype("Int64")

    # ---- ball track from on-ball event locations (start, and end at t+duration for passes/carries/shots)
    bp = []
    for r in ev.itertuples():
        if r.type in BALL_TYPES and not np.isnan(r.x):
            bp.append((r.t, r.x, r.y))
            if r.type in ("Pass", "Carry", "Shot") and not np.isnan(r.end_x):
                bp.append((r.t + (r.duration or 0.0), r.end_x, r.end_y))
    bp = pd.DataFrame(bp, columns=["t", "x", "y"]).sort_values("t").drop_duplicates("t", keep="last")
    bx, by = np.interp(grid, bp.t, bp.x), np.interp(grid, bp.t, bp.y)
    k = np.clip(np.searchsorted(bp.t.to_numpy(), grid), 1, len(bp) - 1)
    near = np.minimum(np.abs(grid - bp.t.to_numpy()[k - 1]), np.abs(grid - bp.t.to_numpy()[k]))
    ball = pd.DataFrame(dict(match_id=mid, t=grid, id="#B", x=np.round(bx, 2), y=np.round(by, 2),
                             visible=near <= 0.5 / HZ))

    # ---- load per player per 5 minutes
    ev["carry_m"] = np.where(ev.type == "Carry", np.hypot(ev.end_x - ev.x, ev.end_y - ev.y), 0.0)
    ev["w"] = (ev.t // 300).astype(int)
    agg = ev[ev.pid.notna()].groupby(["pid", "w"]).agg(
        pressures=("type", lambda s: (s == "Pressure").sum()),
        duels=("type", lambda s: s.isin(["Duel", "50/50"]).sum()),
        carries=("type", lambda s: (s == "Carry").sum()),
        carry_m=("carry_m", "sum"),
        passes=("type", lambda s: (s == "Pass").sum()),
    ).reset_index()
    rows = []
    nwin = int(duration // 300) + 1
    for pid, p in players.items():
        if p["on"] is None:
            continue
        for w in range(nwin):
            a, b = max(p["on"], w * 300.0), min(p["off"], (w + 1) * 300.0, duration)
            if b > a:
                rows.append(dict(pid=p["id"], w=w, name=p["name"], num=p["num"], team=p["side"],
                                 minutes_on=round((b - a) / 60, 2)))
    ld = pd.DataFrame(rows).merge(agg, on=["pid", "w"], how="left").fillna(
        {"pressures": 0, "duels": 0, "carries": 0, "carry_m": 0.0, "passes": 0})
    comps = ["pressures", "duels", "carries", "carry_m", "passes"]
    for c in comps:
        sd = ld[c].std(ddof=0)
        ld[f"z_{c}"] = (ld[c] - ld[c].mean()) / sd if sd > 0 else 0.0
    ld["load_index"] = ld[[f"z_{c}" for c in comps]].sum(axis=1).round(3)
    ld["carry_m"] = ld["carry_m"].round(1)
    ld = ld.rename(columns={"pid": "id"})
    ld.insert(0, "match_id", mid)
    ld.insert(3, "t_start", ld.pop("w") * 300)
    for c in ["pressures", "duels", "carries", "passes"]:
        ld[c] = ld[c].astype(int)
    ld["num"] = ld["num"].astype("Int64")
    ld = ld.drop(columns=[f"z_{c}" for c in comps])

    save(ev.drop(columns=["carry_m", "w"]), "sb_events")
    save(ff, "sb_360")
    save(lu, "sb_lineups")
    save(fr, "sb_frames")
    save(ball, "sb_ball")
    save(ld.sort_values(["t_start", "team", "id"]).reset_index(drop=True), "sb_load")
    meta = dict(match_id=mid, title=f"{home_name} v {away_name}, Euro 2024 final", home=home_name, away=away_name,
                date=match["match_date"], home_score=match["home_score"], away_score=match["away_score"],
                duration_s=round(duration, 1), period_offsets=offset,
                players=[dict(pid=k, **v) for k, v in players.items()])
    (OUT / "sb_match.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), "utf-8")
    print("wrote sb_match.json")


# --------------------------------------------------------------------------- Metrica
MET_FPS = 25


def read_metrica(side: str) -> pd.DataFrame:
    path = RAW / f"Sample_Game_1_RawTrackingData_{side}_Team.csv"
    with open(path, encoding="utf-8") as f:
        f.readline(); f.readline()
        header = f.readline().strip().split(",")
    cols = []
    for i, h in enumerate(header):
        if i < 3:
            cols.append(["period", "frame", "t"][i])
        elif h:
            cols.append(f"{h}_x")
        else:
            cols.append(cols[-1][:-2] + "_y")
    return pd.read_csv(path, skiprows=3, header=None, names=cols)


def smooth_speed(x: np.ndarray, y: np.ndarray, period: np.ndarray, dt: float, win: int = 7, vmax: float = 12.0):
    """Velocity by finite difference, drop physically impossible jumps (> vmax), centred moving average."""
    vx = np.gradient(x, dt)
    vy = np.gradient(y, dt)
    bad = np.hypot(vx, vy) > vmax
    vx[bad] = np.nan; vy[bad] = np.nan
    s = pd.DataFrame(dict(vx=vx, vy=vy, p=period))
    sm = s.groupby("p")[["vx", "vy"]].transform(lambda c: c.rolling(win, center=True, min_periods=3).mean())
    return np.hypot(sm.vx.to_numpy(), sm.vy.to_numpy())


def build_metrica():
    home, away = read_metrica("Home"), read_metrica("Away")
    assert (home.frame.values == away.frame.values).all()
    base = home[["period", "frame", "t"]]
    teams = {"home": home, "away": away}
    # attacking direction per period: flip a period if home's mean x is right of away's (home defending right)
    flip = {}
    for p in sorted(base.period.unique()):
        m = base.period == p
        hx = np.nanmean(home.loc[m, [c for c in home.columns if c.endswith("_x") and c != "Ball_x"]].values)
        ax = np.nanmean(away.loc[m, [c for c in away.columns if c.endswith("_x") and c != "Ball_x"]].values)
        flip[p] = bool(hx > ax)
    print("metrica flip per period:", flip)
    fl = base.period.map(flip).to_numpy()
    dt = 1.0 / MET_FPS
    per = base.period.to_numpy()
    tt = base.t.to_numpy()

    # 10 Hz sampling: nearest 25 fps frame to each 0.1 s grid point, within each period
    keep = np.zeros(len(base), bool)
    for p in np.unique(per):
        idx = np.where(per == p)[0]
        g = np.arange(np.ceil(tt[idx[0]] * HZ) / HZ, tt[idx[-1]] + 1e-9, 1.0 / HZ)
        pos = np.clip(np.searchsorted(tt[idx], g), 0, len(idx) - 1)
        pos2 = np.clip(pos - 1, 0, len(idx) - 1)
        best = np.where(np.abs(tt[idx][pos2] - g) <= np.abs(tt[idx][pos] - g), pos2, pos)
        keep[idx[best]] = True
    tgrid = np.round(tt * HZ) / HZ

    frames, loads = [], []
    plist = []
    for side, df in teams.items():
        for c in [c for c in df.columns if c.endswith("_x")]:
            name = c[:-2]
            if name == "Ball" and side == "away":
                continue
            x = df[c].to_numpy() * L
            y = df[name + "_y"].to_numpy() * W
            x = np.where(fl, L - x, x); y = np.where(fl, W - y, y)
            spd = smooth_speed(x, y, per, dt)
            pid = "#B" if name == "Ball" else f"#P{int(name.replace('Player', ''))}"
            team = "ball" if name == "Ball" else side
            ok = ~np.isnan(x)
            sel = keep & ok
            frames.append(pd.DataFrame(dict(match_id="metrica_game1", t=tgrid[sel], period=per[sel], id=pid,
                                            team=team, x=np.round(np.clip(x[sel], 0, L), 2),
                                            y=np.round(np.clip(y[sel], 0, W), 2), speed=np.round(spd[sel], 2))))
            if name == "Ball":
                continue
            plist.append(dict(id=pid, name=name.replace("Player", "Player "), num=int(name.replace("Player", "")),
                              team=side))
            # full-rate load (25 fps): distance = sum(speed * dt), HSR = distance at speed > 5.5 m/s
            s = np.nan_to_num(spd)
            d = pd.DataFrame(dict(period=per, t=tt, s=s, ok=ok))
            d = d[d.ok]
            pstart = base.groupby("period").t.transform("min").to_numpy()[d.index]
            d["w"] = ((d.t - pstart) // 300).astype(int)
            d["dist"] = d.s * dt
            d["hsr"] = np.where(d.s > 5.5, d.s * dt, 0.0)
            # sprint = a run of consecutive frames with speed > 7 m/s lasting >= 1 s; counted in its start window
            fast = (d.s > 7.0).to_numpy()
            starts = np.flatnonzero(fast & ~np.r_[False, fast[:-1]])
            ends = np.flatnonzero(fast & ~np.r_[fast[1:], False])
            sprint_start = np.zeros(len(d), int)
            for a, b in zip(starts, ends):
                if (b - a + 1) * dt >= 1.0:
                    sprint_start[a] = 1
            d["sprint"] = sprint_start
            g = d.groupby(["period", "w"]).agg(distance_m=("dist", "sum"), hsr_m=("hsr", "sum"),
                                               sprints=("sprint", "sum"), n=("s", "size")).reset_index()
            g["minutes_on"] = g.n / MET_FPS / 60
            g["t_start"] = (g.period.map(base.groupby("period").t.min()).round(1) + g.w * 300).round(1)
            g["id"] = pid
            g["team"] = side
            loads.append(g.drop(columns="n"))

    fr = pd.concat(frames, ignore_index=True)
    names = pd.DataFrame(plist)
    fr = fr.merge(names[["id", "name", "num"]], on="id", how="left")
    fr.loc[fr.id == "#B", "name"] = "Ball"
    fr["num"] = fr["num"].astype("Int64")
    fr = fr[["match_id", "t", "period", "id", "name", "num", "team", "x", "y", "speed"]]
    fr = fr.sort_values(["t", "team", "id"]).reset_index(drop=True)
    # substitutions: the source can show the outgoing and incoming player together for a frame; drop the outgoing one
    cnt = fr[fr.team != "ball"].groupby(["t", "team"]).id.transform("size")
    last_t = fr.groupby("id").t.transform("max")
    over = (fr.team != "ball") & (cnt.reindex(fr.index).fillna(0) > 11) & (last_t - fr.t <= 1.0)
    fr = fr[~over].reset_index(drop=True)
    players = fr[fr.team != "ball"]
    ball = fr[fr.team == "ball"].drop(columns=["name", "num", "team"]).reset_index(drop=True)

    ld = pd.concat(loads, ignore_index=True)
    ld = ld[ld.minutes_on >= 0.5].copy()  # drop slivers (e.g. the last fraction of a second of a half)
    ld["minute_start"] = (ld.period - 1) * 45 + ld.w * 5
    ld = ld.merge(names[["id", "name", "num"]], on="id", how="left")
    ld["dist_per_min"] = ld.distance_m / ld.minutes_on
    ld["hsr_per_min"] = ld.hsr_m / ld.minutes_on
    first = ld[(ld.period == 1) & (ld.w < 3)].groupby("id")[["distance_m", "hsr_m", "minutes_on"]].sum()
    base_d = (first.distance_m / first.minutes_on).rename("b_d")
    base_h = (first.hsr_m / first.minutes_on).rename("b_h")
    ld = ld.join(base_d, on="id").join(base_h, on="id")
    ld["pct_vs_first15"] = ((ld.dist_per_min / ld.b_d - 1) * 100).round(1)
    ld["hsr_pct_vs_first15"] = np.where(ld.b_h > 0, (ld.hsr_per_min / ld.b_h - 1) * 100, np.nan).round(1)
    ld = ld.assign(match_id="metrica_game1", distance_m=ld.distance_m.round(1), hsr_m=ld.hsr_m.round(1),
                   minutes_on=ld.minutes_on.round(2), sprints=ld.sprints.astype(int))
    ld = ld[["match_id", "id", "name", "num", "team", "period", "t_start", "minute_start", "minutes_on", "distance_m",
             "hsr_m", "sprints", "pct_vs_first15", "hsr_pct_vs_first15"]]
    ld = ld.sort_values(["minute_start", "team", "num"]).reset_index(drop=True)

    # events (for the ClickHouse `events` table and backup feed)
    me = pd.read_csv(RAW / "Sample_Game_1_RawEventsData.csv")
    me.columns = ["team", "type", "subtype", "period", "start_frame", "t", "end_frame", "end_t", "from_player",
                  "to_player", "x", "y", "end_x", "end_y"]
    efl = me.period.map(flip).to_numpy()
    for a, b in (("x", "y"), ("end_x", "end_y")):
        xv, yv = me[a] * L, me[b] * W
        me[a] = np.round(np.clip(np.where(efl, L - xv, xv), 0, L), 2)
        me[b] = np.round(np.clip(np.where(efl, W - yv, yv), 0, W), 2)
    me["team"] = me.team.str.lower()
    pid = lambda s: s.map(lambda v: f"#P{int(str(v).replace('Player', ''))}" if isinstance(v, str) else None)
    me["id"] = pid(me.from_player)
    me["to_id"] = pid(me.to_player)
    me.insert(0, "match_id", "metrica_game1")
    me.insert(1, "idx", range(1, len(me) + 1))

    save(players.reset_index(drop=True), "metrica_frames")
    save(ball, "metrica_ball")
    save(ld, "metrica_load")
    save(me, "metrica_events")
    meta = dict(match_id="metrica_game1", title="Metrica Sample Game 1 (anonymised)", fps_raw=MET_FPS, hz=HZ,
                duration_s=float(tt.max()), flip_by_period={int(k): v for k, v in flip.items()},
                players=plist)
    (OUT / "metrica_match.json").write_text(json.dumps(meta, indent=1), "utf-8")
    print("wrote metrica_match.json")


# --------------------------------------------------------------------------- ClickHouse export
# Writes out/ch/<table>__<source>.parquet with exactly the columns of ddl.sql (by name), so they load with
# `INSERT INTO <table> FROM INFILE ... FORMAT Parquet` or load_clickhouse.py.
CH = OUT / "ch"


def build_ch():
    CH.mkdir(exist_ok=True)
    sb_mid = str(json.loads((OUT / "sb_match.json").read_text("utf-8"))["match_id"])

    ints = {"num", "player_id", "jersey", "possession", "minute", "second", "idx", "event_idx", "period",
            "minute_start", "sprints", "pressures", "duels", "carries", "passes"}
    strs = {"match_id", "id", "name", "team", "source", "type", "subtype", "team_side", "to_id", "player_name",
            "outcome", "possession_team", "possession_side"}
    bools = {"visible", "under_pressure", "teammate", "actor", "keeper"}

    def w(df, name):
        df = df.copy()
        for c in df.columns:  # explicit types, so no all-null column is written as Parquet type `null`
            if c in ints:
                df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
            elif c in strs:
                df[c] = df[c].astype("string")
            elif c in bools:
                df[c] = df[c].astype(bool)
            else:
                df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
        df.to_parquet(CH / f"{name}.parquet", index=False)
        print(f"ch {name}: {len(df):,} rows")

    f = read_out("sb_frames")
    b = read_out("sb_ball").assign(period=lambda d: np.where(d.t < f[f.period == 2].t.min(), 1, 2),
                                   name="Ball", num=pd.NA, team="ball")
    fr = pd.concat([f, b], ignore_index=True).assign(match_id=sb_mid, speed=np.nan, source="statsbomb")
    w(fr[["match_id", "t", "period", "id", "name", "num", "team", "x", "y", "speed", "visible", "source"]],
      "frames__statsbomb")
    m = read_out("metrica_frames")
    mb = read_out("metrica_ball").assign(name="Ball", num=pd.NA, team="ball")
    mf = pd.concat([m, mb], ignore_index=True).assign(visible=True, source="metrica")
    w(mf[["match_id", "t", "period", "id", "name", "num", "team", "x", "y", "speed", "visible", "source"]],
      "frames__metrica")

    e = read_out("sb_events").rename(columns={"pid": "id"}).assign(match_id=sb_mid, subtype=None, to_id="",
                                                                    end_t=np.nan)
    e["id"] = e["id"].fillna("")
    e["end_t"] = e.t + e.duration.fillna(0)
    ev_cols = ["match_id", "t", "id", "idx", "period", "minute", "second", "type", "subtype", "team", "team_side",
               "to_id", "player_id", "player_name", "jersey", "x", "y", "end_x", "end_y", "end_t", "outcome",
               "under_pressure", "possession", "possession_team", "possession_side", "duration", "xg"]
    w(e[ev_cols], "events__statsbomb")
    me = read_out("metrica_events")
    me = me.assign(team_side=me.team, id=me.id.fillna(""), to_id=me.to_id.fillna(""), minute=(me.t // 60).astype(int),
                   second=(me.t % 60).astype(int), player_id=pd.NA, player_name=me.from_player, jersey=pd.NA,
                   outcome=None, under_pressure=False, possession=pd.NA, possession_team=None,
                   possession_side="", duration=me.end_t - me.t, xg=np.nan)
    w(me[ev_cols], "events__metrica")

    ff = read_out("sb_360").assign(match_id=sb_mid)
    w(ff[["match_id", "t", "id", "event_idx", "team", "teammate", "actor", "keeper", "x", "y"]], "freeze__statsbomb")

    ld_cols = ["match_id", "t", "id", "name", "num", "team", "period", "minute_start", "minutes_on", "distance_m",
               "hsr_m", "sprints", "pct_vs_first15", "hsr_pct_vs_first15", "pressures", "duels", "carries",
               "carry_m", "passes", "load_index"]
    sl = read_out("sb_load").rename(columns={"t_start": "t"}).assign(match_id=sb_mid)
    sl["minute_start"] = (sl.t // 60).astype(int)
    sl["period"] = np.where(sl.t < f[f.period == 2].t.min(), 1, 2)
    ml = read_out("metrica_load").rename(columns={"t_start": "t"})
    w(sl.reindex(columns=ld_cols), "load_5min__statsbomb")
    w(ml.reindex(columns=ld_cols), "load_5min__metrica")


def read_out(name):
    return pd.read_parquet(OUT / f"{name}.parquet")


# --------------------------------------------------------------------------- context
def build_context():
    boot = json.loads((RAW / "fpl_bootstrap_static.json").read_text("utf-8"))
    team = next(t for t in boot["teams"] if t["name"] == "Fulham")
    pos = {p["id"]: p["singular_name_short"] for p in boot["element_types"]}
    keep = ["id", "web_name", "first_name", "second_name", "element_type", "minutes", "status", "news",
            "chance_of_playing_next_round", "form", "starts"]
    rows = [{k: e.get(k) for k in keep} | {"position": pos.get(e["element_type"])}
            for e in boot["elements"] if e["team"] == team["id"]]
    out = dict(source="https://fantasy.premierleague.com/api/bootstrap-static/", team_id=team["id"],
               team="Fulham", players=sorted(rows, key=lambda r: -(r["minutes"] or 0)))
    (OUT / "fpl_fulham.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
    print(f"wrote fpl_fulham.json: {len(rows)} players")

    files = sorted(RAW.glob("skc_*physical*.csv"))
    if files:
        dfs = [pd.read_csv(f).assign(source_file=f.name[4:]) for f in files]
        df = pd.concat(dfs, ignore_index=True)
        df.to_csv(OUT / "skillcorner_physical.csv", index=False)
        print(f"wrote skillcorner_physical.csv: {len(df):,} rows from {[f.name for f in files]}")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["statsbomb", "metrica"]
    for s in steps:
        globals()[f"build_{s}"]()
