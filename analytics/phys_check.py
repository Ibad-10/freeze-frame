"""Physical metrics cross-check: distance, HSR and sprints per 5 minutes for 3 Metrica players.

python phys_check.py  -> writes phys_check.json

Independent path: kloppy parses the raw Metrica CSVs (its own parser, not data/build.py), and
speed comes from Shaw's Savitzky-Golay velocity (window 7, polyorder 1, 12 m/s outlier cut),
not our moving average. Compared with:
  a) data/out/ch/load_5min__metrica.parquet (data/build.py at 25 fps, the file loaded into ClickHouse);
  b) ClickHouse: the load_5min SQL from data/load_from_url.sql run read-only on the `frames` table (10 Hz),
     and the `load_5min` table itself if it holds metrica_game1.
Definitions (same as the app): distance = sum(speed * dt); HSR = distance at speed > 5.5 m/s;
sprint = a run above 7 m/s lasting at least 1 s, counted in the window where it starts.
"""
import json
import os

import numpy as np
import pandas as pd
import scipy.signal as signal

from pc_ref import HERE, ROOT

RAW = os.path.join(ROOT, "data", "raw")
PLAYERS = {"#P3": ("home", 3), "#P8": ("home", 8), "#P23": ("away", 23)}
FPS, DT = 25, 0.04
HSR, SPRINT, SPRINT_S, VMAX = 5.5, 7.0, 1.0, 12.0


def kloppy_df():
    from kloppy import metrica
    ds = metrica.load_tracking_csv(os.path.join(RAW, "Sample_Game_1_RawTrackingData_Home_Team.csv"),
                                   os.path.join(RAW, "Sample_Game_1_RawTrackingData_Away_Team.csv"))
    L, W = ds.metadata.pitch_dimensions.pitch_length, ds.metadata.pitch_dimensions.pitch_width
    cols = ["period_id", "timestamp"] + [f"{t}_{n}_{a}" for t, n in PLAYERS.values() for a in "xy"]
    df = ds.to_df()[cols].copy()
    df["ts"] = df.timestamp.dt.total_seconds()
    return df, float(L), float(W)


def sg_speed(x, y):
    """Shaw's calc_player_velocities on one half."""
    vx, vy = np.diff(x, prepend=np.nan) / DT, np.diff(y, prepend=np.nan) / DT
    bad = np.hypot(vx, vy) > VMAX
    vx[bad], vy[bad] = np.nan, np.nan
    vx = signal.savgol_filter(vx, 7, 1, mode="nearest")
    vy = signal.savgol_filter(vy, 7, 1, mode="nearest")
    return np.hypot(vx, vy)


def windows_for(df, team, num, L, W):
    out = []
    for per, d in df.groupby("period_id"):
        x = d[f"{team}_{num}_x"].to_numpy(float) * L
        y = d[f"{team}_{num}_y"].to_numpy(float) * W
        on = ~np.isnan(x)
        s = np.nan_to_num(sg_speed(x, y))
        w = ((d.ts.to_numpy() - d.ts.to_numpy()[0]) // 300).astype(int)
        fast = (s > SPRINT) & on
        starts = np.flatnonzero(fast & ~np.r_[False, fast[:-1]])
        ends = np.flatnonzero(fast & ~np.r_[fast[1:], False])
        sp = np.zeros(len(s), int)
        for a, b in zip(starts, ends):
            if (b - a + 1) * DT >= SPRINT_S:
                sp[a] = 1
        step = np.hypot(np.diff(x, prepend=np.nan), np.diff(y, prepend=np.nan))
        step[~np.isfinite(step) | (step / DT > VMAX)] = 0.0
        g = pd.DataFrame({"w": w, "on": on, "dist": np.where(on, s * DT, 0), "hsr": np.where(on & (s > HSR), s * DT, 0),
                          "sprint": sp, "path": np.where(on, step, 0)}).groupby("w")
        a = g.agg(n=("on", "sum"), distance_m=("dist", "sum"), hsr_m=("hsr", "sum"), sprints=("sprint", "sum"),
                  path_m=("path", "sum")).reset_index()
        a["minutes_on"] = a.n / FPS / 60
        a = a[a.minutes_on >= 0.5]
        a["minute_start"] = (int(per) - 1) * 45 + a.w * 5
        out.append(a.drop(columns=["n", "w"]))
    return pd.concat(out, ignore_index=True)


CH_SQL = """
WITH
    ps AS (SELECT period, min(t) AS p0 FROM frames WHERE match_id = {mid:String} GROUP BY period),
    f AS (
        SELECT fr.id AS id, fr.period AS period, fr.t AS t, coalesce(fr.speed, 0) AS s,
               intDiv(toUInt32(round((fr.t - ps.p0) * 10)), 3000) AS w,
               s > 7 AND (lagInFrame(coalesce(fr.speed, 0), 1, 0) OVER o) <= 7 AS run_start
        FROM frames AS fr INNER JOIN ps ON fr.period = ps.period
        WHERE fr.match_id = {mid:String} AND fr.id IN {ids:Array(String)}
        WINDOW o AS (PARTITION BY fr.id, fr.period ORDER BY fr.t ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING)
    ),
    runs AS (SELECT id, period, t, w, s,
                    sum(toUInt32(run_start)) OVER (PARTITION BY id, period ORDER BY t ROWS UNBOUNDED PRECEDING) AS run_no
             FROM f),
    sprint_runs AS (SELECT id, period, argMin(w, t) AS start_w, count() AS ticks FROM runs WHERE s > 7
                    GROUP BY id, period, run_no HAVING ticks >= 10),
    win AS (SELECT id, period, w, count() / 600 AS minutes_on, sum(s * 0.1) AS distance_m, sumIf(s * 0.1, s > 5.5) AS hsr_m
            FROM f GROUP BY id, period, w HAVING minutes_on >= 0.5),
    sp AS (SELECT id, period, start_w AS w, count() AS n FROM sprint_runs GROUP BY id, period, start_w)
SELECT win.id, toUInt16((win.period - 1) * 45 + win.w * 5) AS minute_start, win.minutes_on, win.distance_m, win.hsr_m,
       coalesce(sp.n, 0) AS sprints
FROM win LEFT JOIN sp ON win.id = sp.id AND win.period = sp.period AND win.w = sp.w
ORDER BY win.id, minute_start
"""


def clickhouse(ids, mid):
    from ch_ro import client
    c = client()
    p = {"ids": list(ids), "mid": mid}
    cols = ["id", "minute_start", "minutes_on", "distance_m", "hsr_m", "sprints"]
    sql_df = pd.DataFrame(c.query(CH_SQL, parameters=p).result_rows, columns=cols)
    tbl = c.query("SELECT id, minute_start, minutes_on, distance_m, hsr_m, sprints FROM load_5min "
                  "WHERE match_id = {mid:String} AND id IN {ids:Array(String)}", parameters=p).result_rows
    return sql_df, pd.DataFrame(tbl, columns=cols)


def compare(ref, other, label):
    m = ref.merge(other, on=["id", "minute_start"], suffixes=("_ref", "_o"))
    if m.empty:
        return {"source": label, "windows": 0}
    res = {"source": label, "windows": int(len(m))}
    for k in ("distance_m", "hsr_m"):
        d = m[f"{k}_o"] - m[f"{k}_ref"]
        res[k] = {"mean_abs_diff_m": round(float(d.abs().mean()), 1),
                  "median_pct_diff": round(float((d / m[f"{k}_ref"].where(m[f"{k}_ref"] > 20)).abs().median() * 100), 2),
                  "total_ref": round(float(m[f"{k}_ref"].sum()), 1), "total_other": round(float(m[f"{k}_o"].sum()), 1),
                  "total_pct_diff": round(float(d.sum() / m[f"{k}_ref"].sum() * 100), 2)}
    ds = m.sprints_o - m.sprints_ref
    res["sprints"] = {"total_ref": int(m.sprints_ref.sum()), "total_other": int(m.sprints_o.sum()),
                      "windows_equal": round(float((ds == 0).mean()), 3), "max_abs_window_diff": int(ds.abs().max())}
    return res


def run():
    df, L, W = kloppy_df()
    ref = pd.concat([windows_for(df, t, n, L, W).assign(id=pid) for pid, (t, n) in PLAYERS.items()], ignore_index=True)
    pq = pd.read_parquet(os.path.join(ROOT, "data", "out", "ch", "load_5min__metrica.parquet"))
    pq = pq[pq.id.isin(PLAYERS)][["id", "minute_start", "minutes_on", "distance_m", "hsr_m", "sprints"]]
    out = {"players": list(PLAYERS), "pitch_m": [L, W],
           "reference": "kloppy metrica parser + Shaw Savitzky-Golay velocity (window 7, order 1, 12 m/s cut), 25 fps",
           "per_player_ref": {pid: {"distance_m": round(float(g.distance_m.sum()), 1), "path_m": round(float(g.path_m.sum()), 1),
                                    "hsr_m": round(float(g.hsr_m.sum()), 1), "sprints": int(g.sprints.sum())}
                              for pid, g in ref.groupby("id")},
           "vs_parquet_build_py": compare(ref, pq, "data/out/ch/load_5min__metrica.parquet (build.py, 25 fps)")}
    try:
        for mid in ("metrica_game1", "metrica_g1"):
            sql_df, tbl = clickhouse(PLAYERS, mid)
            out[f"vs_clickhouse_sql_on_frames_{mid}"] = compare(ref, sql_df, f"ClickHouse frames {mid} (10 Hz) + load_from_url.sql load query")
            out[f"vs_clickhouse_load_5min_table_{mid}"] = compare(ref, tbl, f"ClickHouse load_5min table, match_id {mid}")
    except Exception as e:  # report, don't hide
        out["clickhouse_error"] = f"{type(e).__name__}: {str(e)[:300]}"
    with open(os.path.join(HERE, "phys_check.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
