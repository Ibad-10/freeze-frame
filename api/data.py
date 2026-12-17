"""Frame store: loads the chosen source into memory (numpy-backed) and builds contract frames on demand.

Sources, in order of preference: video rows -> sb_frames -> metrica_frames -> contracts/mock/frames.json (synthetic).
Pick with SOURCE=video|statsbomb|metrica.
"""
import json
import logging
import threading
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config

log = logging.getLogger("data")

META = {
    "video": dict(title="Research sample clip (broadcast, tracked on Modal GPUs)",
                  home=dict(name="Team A", short="TMA", color="#ffffff"),
                  away=dict(name="Team B", short="TMB", color="#e63946")),
    "statsbomb": dict(title="Spain v England, Euro 2024 final (StatsBomb open data)",
                      home=dict(name="Spain", short="ESP", color="#e63946"),
                      away=dict(name="England", short="ENG", color="#ffffff")),
    "metrica": dict(title="Metrica Sample Game 1 (anonymised tracking)",
                    home=dict(name="Home", short="HOM", color="#ffffff"),
                    away=dict(name="Away", short="AWY", color="#e63946")),
    "mock": dict(title="SYNTHETIC mock match", home=dict(name="Home FC", short="HOM", color="#ffffff"),
                 away=dict(name="Away FC", short="AWY", color="#e63946")),
}


def _clock(t: float) -> str:
    t = max(0.0, float(t))
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def _speed(df: pd.DataFrame) -> pd.Series:
    df = df.sort_values(["id", "tick"])
    dx = df.groupby("id")["x"].diff()
    dy = df.groupby("id")["y"].diff()
    dt = df.groupby("id")["tick"].diff() / 10.0
    sp = (np.hypot(dx, dy) / dt).where(dt > 0)
    sp = sp.clip(upper=11.0)
    sp = sp.groupby(df["id"]).transform(lambda s: s.rolling(5, min_periods=1, center=True).mean())
    return sp.fillna(0.0).reindex(df.index)


@dataclass
class Store:
    source: str
    match_id: str
    df: pd.DataFrame  # columns: tick, id, team, x, y, speed, visible (players only)
    ball: pd.DataFrame  # columns: tick, x, y
    meta: dict
    goals: list = field(default_factory=list)  # [(t, "home"|"away")]
    synthetic: bool = False
    events: pd.DataFrame = None
    positions: dict = field(default_factory=dict)  # id -> position label (StatsBomb lineups)
    names: dict = field(default_factory=dict)  # id -> {short_name, full_name, position, country} (player_names table)

    def __post_init__(self):
        self.df = self.df.sort_values(["tick", "id"]).reset_index(drop=True)
        self.ticks, starts = np.unique(self.df["tick"].to_numpy(), return_index=True)
        self.starts = np.append(starts, len(self.df))
        self.ids = self.df["id"].to_numpy()
        self.team = self.df["team"].to_numpy()
        self.x = self.df["x"].to_numpy(dtype=float)
        self.y = self.df["y"].to_numpy(dtype=float)
        self.sp = self.df["speed"].to_numpy(dtype=float)
        self.vis = self.df["visible"].to_numpy(dtype=bool)
        b = self.ball.sort_values("tick")
        self.bticks = b["tick"].to_numpy()
        self.bx, self.by = b["x"].to_numpy(dtype=float), b["y"].to_numpy(dtype=float)
        info = self.df.drop_duplicates("id").set_index("id")
        self.pinfo = {i: dict(name=str(r.get("name", "") or i), num=int(r["num"]) if pd.notna(r.get("num")) else 0,
                              team=r["team"]) for i, r in info.iterrows()}
        self.t0 = float(self.ticks[0]) / 10 if len(self.ticks) else 0.0
        self.t1 = float(self.ticks[-1]) / 10 if len(self.ticks) else 0.0

    # ---- dense matrices for vectorised detectors ------------------------------------------------
    def matrices(self):
        """(cols ids, cols teams, X[T,P], Y[T,P], S[T,P], BX[T], BY[T]); NaN where a player is absent."""
        if getattr(self, "_mats", None) is None:
            cols = sorted(self.pinfo, key=lambda i: (self.pinfo[i]["team"], int(i[2:]) if i[2:].isdigit() else 0))
            ci = {c: k for k, c in enumerate(cols)}
            T, P = len(self.ticks), len(cols)
            X, Y, S = (np.full((T, P), np.nan) for _ in range(3))
            row = np.repeat(np.arange(T), np.diff(self.starts))
            col = np.array([ci[i] for i in self.ids])
            X[row, col], Y[row, col], S[row, col] = self.x, self.y, self.sp
            k = self.ticks.astype(float)
            BX = np.interp(k, self.bticks, self.bx) if len(self.bticks) else np.full(T, 52.5)
            BY = np.interp(k, self.bticks, self.by) if len(self.bticks) else np.full(T, 34.0)
            self._mats = (cols, np.array([self.pinfo[c]["team"] for c in cols]), X, Y, S, BX, BY)
        return self._mats

    # ---- lookup -------------------------------------------------------------------------------
    def tick_index(self, t: float) -> int:
        k = int(round(t * 10))
        i = int(np.searchsorted(self.ticks, k))
        if i >= len(self.ticks):
            return len(self.ticks) - 1
        if i > 0 and abs(self.ticks[i - 1] - k) <= abs(self.ticks[i] - k):
            return i - 1
        return i

    def ball_at(self, t: float):
        if len(self.bticks) == 0:
            return None
        k = t * 10
        return dict(x=round(float(np.interp(k, self.bticks, self.bx)), 2), y=round(float(np.interp(k, self.bticks, self.by)), 2))

    def rows_at(self, t: float) -> pd.DataFrame:
        i = self.tick_index(t)
        s, e = self.starts[i], self.starts[i + 1]
        return pd.DataFrame(dict(id=self.ids[s:e], team=self.team[s:e], x=self.x[s:e], y=self.y[s:e],
                                 speed=self.sp[s:e], visible=self.vis[s:e], t=self.ticks[i] / 10))

    def arrays_at_index(self, i: int):
        s, e = self.starts[i], self.starts[i + 1]
        return self.ids[s:e], self.team[s:e], self.x[s:e], self.y[s:e], self.sp[s:e]

    def score_at(self, t: float) -> dict:
        h = sum(1 for gt, side in self.goals if gt <= t and side == "home")
        a = sum(1 for gt, side in self.goals if gt <= t and side == "away")
        return dict(home=h, away=a)

    def period_at(self, t: float) -> int:
        return 1 if t < self.meta.get("half2_t", 1e9) else 2

    def frame(self, t: float) -> dict:
        i = self.tick_index(t)
        s, e = self.starts[i], self.starts[i + 1]
        tt = round(self.ticks[i] / 10, 1)
        players = []
        for j in range(s, e):
            pid = self.ids[j]
            inf = self.pinfo.get(pid, {})
            players.append(dict(id=pid, name=inf.get("name", pid), num=inf.get("num", 0), team=self.team[j],
                                x=round(float(self.x[j]), 2), y=round(float(self.y[j]), 2),
                                speed=round(float(self.sp[j]), 2), visible=bool(self.vis[j])))
        return dict(t=tt, clock=_clock(tt), period=self.period_at(tt), score=self.score_at(tt),
                    ball=self.ball_at(tt) or dict(x=52.5, y=34.0), players=players)


# ---- loaders ------------------------------------------------------------------------------------
def _finish(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["tick"] = (df["t"].astype(float) * 10).round().astype(int)
    if "visible" not in df.columns:
        df["visible"] = True
    df["visible"] = df["visible"].fillna(True).astype(bool)
    df = df.groupby(["tick", "id"], as_index=False).agg(
        {**{c: "first" for c in df.columns if c not in ("tick", "id", "x", "y", "visible", "speed")},
         "x": "mean", "y": "mean", "visible": "max"})
    df["x"] = df["x"].clip(-2, 107)
    df["y"] = df["y"].clip(-2, 70)
    df["speed"] = _speed(df)
    for c in ("name", "num"):
        if c not in df.columns:
            df[c] = None
    return df


def _split_ball(df: pd.DataFrame):
    is_ball = (df["id"].astype(str).str.upper().isin(["#B", "BALL"])) | (df["team"].astype(str).str.lower() == "ball")
    return df[~is_ball], df[is_ball]


def _load_video():
    files = sorted(config.VIDEO_OUT.glob("*_rows.parquet"))
    if not files:
        return None
    raw = pd.read_parquet(files[0])
    raw = raw[raw["x"].notna() & raw["y"].notna()]
    team = raw["team"].astype(str).str.lower()
    ball = raw[team == "ball"]
    pl = raw[team.isin(["home", "away"])].copy()
    order = {tid: n + 1 for n, tid in enumerate(pl.groupby("track_id")["t"].min().sort_values().index)}
    pl["id"] = pl["track_id"].map(lambda v: f"#P{order[v]}")
    pl["num"] = pl["track_id"].map(order)
    pl["name"] = pl.apply(lambda r: f"{r['team'].title()} {order[r['track_id']]}", axis=1)
    pl["team"] = pl["team"].str.lower()
    df = _finish(pl[["t", "id", "name", "num", "team", "x", "y"]])
    b = ball.assign(tick=(ball["t"] * 10).round().astype(int)).groupby("tick", as_index=False)[["x", "y"]].mean()
    if b.empty:
        b = pd.DataFrame(dict(tick=[], x=[], y=[]))
    return Store("video", files[0].stem.replace("_rows", ""), df, b, dict(META["video"]))


def _sb_goals_and_ball(home_names: set):
    f = config.DATA_OUT / "sb_events.parquet"
    if not f.exists():
        return [], None, None
    ev = pd.read_parquet(f)
    home_team = None
    if home_names and "player_name" in ev.columns:
        m = ev[ev["player_name"].isin(home_names)]["team"]
        home_team = m.mode().iloc[0] if not m.empty else None
    if home_team is None:
        home_team = "Spain"
    goals = []
    typ = ev["type"].astype(str)
    out = ev.get("outcome", pd.Series([""] * len(ev))).astype(str)
    for _, r in ev[(typ == "Shot") & (out == "Goal")].iterrows():
        goals.append((float(r["t"]), "home" if r["team"] == home_team else "away"))
    for _, r in ev[typ == "Own Goal For"].iterrows():
        goals.append((float(r["t"]), "home" if r["team"] == home_team else "away"))
    b = ev[ev["x"].notna()][["t", "x", "y"]].copy()
    b["tick"] = (b["t"] * 10).round().astype(int)
    b = b.groupby("tick", as_index=False)[["x", "y"]].mean()
    ev["side"] = np.where(ev["team"] == home_team, "home", "away")
    return goals, b, ev


def _load_statsbomb():
    f = config.DATA_OUT / "sb_frames.parquet"
    if not f.exists():
        return None
    raw = pd.read_parquet(f)
    pl, ball = _split_ball(raw)
    df = _finish(pl)
    home_names = set(df[df["team"] == "home"]["name"].dropna().astype(str))
    goals, evball, ev = _sb_goals_and_ball(home_names)
    fb = config.DATA_OUT / "sb_ball.parquet"
    if ball.empty and fb.exists():
        ball = pd.read_parquet(fb)
    if not ball.empty:
        b = ball.assign(tick=(ball["t"] * 10).round().astype(int)).groupby("tick", as_index=False)[["x", "y"]].mean()
    else:
        b = evball if evball is not None else pd.DataFrame(dict(tick=[], x=[], y=[]))
    meta = dict(META["statsbomb"])
    if "period" in raw.columns and (raw["period"] == 2).any():
        meta["half2_t"] = float(raw[raw["period"] == 2]["t"].min())
    positions = {}
    fl = config.DATA_OUT / "sb_lineups.parquet"
    if fl.exists():
        lu = pd.read_parquet(fl)
        positions = {r["id"]: str(r["position"]) for _, r in lu[lu["id"].notna()].iterrows()}
    mid = str(raw["match_id"].iloc[0]) if "match_id" in raw.columns else "sb_euro2024_final"
    return Store("statsbomb", mid, df, b, meta, goals=goals, events=ev, positions=positions)


def _load_metrica():
    f = config.DATA_OUT / "metrica_frames.parquet"
    if not f.exists():
        return None
    raw = pd.read_parquet(f)
    pl, ball = _split_ball(raw)
    fb = config.DATA_OUT / "metrica_ball.parquet"
    if ball.empty and fb.exists():
        ball = pd.read_parquet(fb)
    ball = ball[ball["x"].notna()]
    df = _finish(pl.drop(columns=[c for c in ("speed",) if c in pl.columns]))
    if df["name"].isna().all():
        df["name"] = df["team"].str.title() + " " + df["id"].str.replace("#P", "")
    if df["num"].isna().all():
        df["num"] = df["id"].str.extract(r"(\d+)")[0].astype(int)
    b = ball.assign(tick=(ball["t"] * 10).round().astype(int)).groupby("tick", as_index=False)[["x", "y"]].mean()
    meta = dict(META["metrica"])
    if "period" in raw.columns and (raw["period"] == 2).any():
        meta["half2_t"] = float(raw[raw["period"] == 2]["t"].min())
    return Store("metrica", "metrica_game1", df, b, meta)


def _load_mock():
    frames = json.loads((config.MOCK / "frames.json").read_text())
    rows, balls = [], []
    for fr in frames:
        for p in fr["players"]:
            rows.append(dict(t=fr["t"], id=p["id"], name=p["name"], num=p["num"], team=p["team"], x=p["x"], y=p["y"],
                             visible=p["visible"]))
        balls.append(dict(tick=int(round(fr["t"] * 10)), x=fr["ball"]["x"], y=fr["ball"]["y"]))
    return Store("mock", "mock", _finish(pd.DataFrame(rows)), pd.DataFrame(balls), dict(META["mock"]), synthetic=True)


LOADERS = {"video": _load_video, "statsbomb": _load_statsbomb, "metrica": _load_metrica}
_store = None
_lock = threading.Lock()


def load(source: str = None) -> Store:
    order = [source] if source else (["video", "statsbomb", "metrica"] if not config.SOURCE else [config.SOURCE])
    for s in order + [x for x in ("statsbomb", "metrica", "video") if x not in order]:
        try:
            st = LOADERS[s]()
        except Exception as e:  # noqa: BLE001
            log.warning("source %s failed to load: %s", s, e)
            st = None
        if st is not None and not source and not config.SOURCE and s == "video" and st.t1 - st.t0 < 120:
            log.info("video feed is only %.0fs; auto mode prefers a full match (set SOURCE=video to force it)", st.t1 - st.t0)
            continue
        if st is not None and len(st.ticks) > 0:
            log.info("feed source: %s (%d ticks, %.0f-%.0fs)", s, len(st.ticks), st.t0, st.t1)
            return st
    log.warning("feed source: SYNTHETIC mock frames (no real data in data/out or video/out yet)")
    return _load_mock()


def _attach_names(st: Store):
    """Known names from the ClickHouse player_names table (StatsBomb short names), when it exists."""
    try:
        import ch

        c = ch.client()
        if c is None:
            return
        df = c.query_df("SELECT id, full_name, short_name, position, country FROM player_names WHERE match_id = {m:String}",
                        parameters={"m": str(st.match_id)})
        st.names = {r["id"]: dict(short_name=r["short_name"], full_name=r["full_name"], position=r["position"],
                                  country=r["country"]) for _, r in df.iterrows()}
        for pid, n in st.names.items():
            if n.get("position") and not st.positions.get(pid):
                st.positions[pid] = n["position"]
        log.info("player_names: %d known names", len(st.names))
    except Exception as e:  # noqa: BLE001
        log.info("player_names unavailable: %s", str(e)[:120])


def store() -> Store:
    global _store
    if _store is None:
        with _lock:
            if _store is None:
                _store = load()
                _attach_names(_store)
    return _store


def reload(source: str = None) -> Store:
    global _store
    with _lock:
        _store = load(source)
        _attach_names(_store)
    return _store
