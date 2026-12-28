"""Continuous play-by-play commentary from StatsBomb events, voiced with ElevenLabs Flash.

GET /api/commentary?match_id=&from_t=&to_t= -> [{t, say, audio_url, word_times, refs, kind}]
Lines are built only from events in ClickHouse (one per ~6 s bucket). Audio is cached on disk in the
same folder /api/audio serves, so a line is synthesised once. Background thread prewarms the first
minutes and the run-up to each moment.
"""
import base64
import hashlib
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
from fastapi import APIRouter, Query

import ch
import config
import tts

log = logging.getLogger("commentary")
router = APIRouter()
VOICE = "9rR45HW0vcBmpCbkc4m9"  # Nathaniel, live football commentator
MODEL = "eleven_flash_v2_5"
BUCKET = 6.0
_lines: dict = {}
_lock = threading.Lock()
_pool = ThreadPoolExecutor(4)

SQL = """
SELECT t, type, id, outcome, team_side,
       leadInFrame(id)   OVER w AS next_id,
       leadInFrame(type) OVER w AS next_type
FROM events WHERE match_id = {m:String}
WINDOW w AS (ORDER BY idx ROWS BETWEEN CURRENT ROW AND 1 FOLLOWING)
ORDER BY idx
"""


def _names(m):
    rows = ch.client().query("SELECT id, short_name FROM player_names WHERE match_id = {m:String}",
                             parameters={"m": m}).result_rows
    return {i: n for i, n in rows}


def _pick(seq, h):
    return seq[h % len(seq)]


def build(m: str) -> list:
    """One line per bucket from the events in it. Every name comes from the event row."""
    with _lock:
        if m in _lines:
            return _lines[m]
    rows = config.VIDEO_OUT / f"{m}_rows.parquet"
    if rows.exists():
        out = _video_lines(m, rows)
        with _lock:
            _lines[m] = out
        return out
    c = ch.client()
    if c is None:
        return []
    names = _names(m)
    ev = c.query(SQL, parameters={"m": m}).result_rows
    buckets: dict = {}
    for t, typ, pid, outcome, side, nid, ntyp in ev:
        if pid in names:
            buckets.setdefault(int(t // BUCKET), []).append((t, typ, pid, outcome, nid if ntyp == "Ball Receipt*" else None))
    out = []
    for b, items in sorted(buckets.items()):
        parts, refs = [], []
        for t, typ, pid, outcome, rec in items:
            n, h = names[pid], int(t * 10)
            if typ == "Shot":
                parts.append(_pick([f"{n} shoots!", f"{n} lets fly!", f"{n} has a go!"], h)
                             + (" GOAL!" if outcome == "Goal" else " Saved!" if outcome == "Saved" else ""))
            elif typ == "Pass" and rec in names:
                parts.append(_pick([f"{n} to {names[rec]}.", f"{n}... finds {names[rec]}.", f"{n}, out to {names[rec]}."], h))
                refs.append(rec)
            elif typ == "Pass" and outcome and outcome != "Complete":
                parts.append(_pick([f"{n} gives it away.", f"Loose from {n}."], h))
            elif typ == "Pressure":
                parts.append(_pick([f"{n} closes him down!", f"{n} presses."], h))
            elif typ == "Dribble":
                parts.append(f"{n} takes him on!")
            elif typ in ("Interception", "Ball Recovery"):
                parts.append(_pick([f"{n} wins it back.", f"Picked off by {n}."], h))
            elif typ == "Clearance":
                parts.append(f"Cleared by {n}.")
            elif typ == "Block":
                parts.append(f"Blocked by {n}!")
            else:
                continue
            refs.append(pid)
            if len(parts) == 3:
                break
        if parts:
            out.append(dict(t=round(items[0][0], 1), say=" ".join(parts), refs=list(dict.fromkeys(refs)), kind="play", draw=[]))
    with _lock:
        _lines[m] = out
    log.info("commentary: %d lines for %s", len(out), m)
    return out


def _video_lines(m, path, step=3.5):
    """Play-by-play from tracking rows (metres): carrier = nearest player to the ball."""
    import numpy as np
    import pandas as pd
    d = pd.read_parquet(path, columns=["t", "track_id", "player_id", "team", "role", "x", "y"])
    ball = d[d.role == "ball"].set_index("t")
    pl = d[(d.role == "player") & d.team.isin(["home", "away"])]
    side = {"home": "the home side", "away": "the away side"}
    out, prev = [], None
    for t0 in np.arange(0, d.t.max() - 1, step):
        t = float(min(ball.index, key=lambda v: abs(v - t0))) if len(ball) else t0
        b = ball.loc[[t]].iloc[0] if len(ball) else None
        f = pl[(pl.t - t).abs() < 0.05]
        if b is None or f.empty:
            continue
        dist = np.hypot(f.x - b.x, f.y - b.y)
        car = f.iloc[int(dist.argmin())]
        later = pl[(pl.track_id == car.track_id) & (pl.t.between(t, t + 1.0))]
        sp = float(np.hypot(later.x.diff(), later.y.diff()).sum() / max(later.t.max() - later.t.min(), 0.04) * 3.6) if len(later) > 2 else None
        opp = f[f.team != car.team]
        gap = float(np.hypot(opp.x - car.x, opp.y - car.y).min()) if len(opp) else None
        who = f"Player {int(car.player_id) % 100}"
        h = int(t * 10)
        if prev and prev != car.team:
            say = _pick([f"Turnover! {side[car.team].capitalize()} win it.", f"Won back by {side[car.team]}."], h)
        elif dist.min() > 3:
            say = _pick(["Ball's loose...", "Nobody on it yet..."], h)
        else:
            say = _pick([f"{who} for {side[car.team]}", f"{who} on the ball"], h)
            if sp and sp > 3:
                say += f", driving on at {sp:.0f} kilometres an hour"
            say += "."
            if gap is not None and gap < 4:
                say += f" Pressure, {gap:.0f} metres away!"
        prev = car.team
        out.append(dict(t=round(t, 1), say=say, refs=[f"#P{int(car.track_id)}"], kind="play", draw=[]))
    log.info("video commentary: %d lines for %s", len(out), m)
    return out


def speak(text: str):
    key = config.env("ELEVENLABS_API_KEY")
    if not key:
        return None
    k = hashlib.sha256(f"{VOICE}|{MODEL}|{text}".encode()).hexdigest()[:20]
    mp3, meta = tts.DIR / f"{k}.mp3", tts.DIR / f"{k}.json"
    if not (mp3.exists() and meta.exists()):
        if not tts.spend(text):
            return None
        try:
            r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}/with-timestamps",
                           headers={"xi-api-key": key}, params={"output_format": "mp3_44100_128"},
                           json={"text": text, "model_id": MODEL}, timeout=20)
            r.raise_for_status()
            j = r.json()
        except Exception as e:  # noqa: BLE001
            log.warning("commentary tts failed: %s", str(e)[:160])
            tts.refund(text)
            return None
        mp3.write_bytes(base64.b64decode(j["audio_base64"]))
        meta.write_text(json.dumps(tts._words(j.get("alignment") or {})))
    return dict(audio_url=f"/api/audio/{k}.mp3", word_times=json.loads(meta.read_text()))


def _voice(line):
    if not line.get("audio_url"):
        v = speak(line["say"])
        if v:
            line.update(v)
    return line


@router.get("/api/commentary")
def commentary(match_id: str = "3943043", from_t: float = 0, to_t: float = 60):
    to_t = min(to_t, from_t + 60)
    lines = [l for l in build(match_id) if from_t <= l["t"] < to_t]
    list(_pool.map(_voice, lines))
    # stay ahead of the clock: voice the next window in the background
    for l in build(match_id):
        if to_t <= l["t"] < to_t + 60 and not l.get("audio_url"):
            _pool.submit(_voice, l)
    return lines


def prewarm(match_id="3943043", starts=(0.0,)):
    def run():
        try:
            lines = build(match_id)
            for s in starts:
                for l in lines:
                    if s - 120 <= l["t"] < s + 60:
                        _voice(l)
        except Exception as e:  # noqa: BLE001
            log.warning("commentary prewarm failed: %s", str(e)[:160])
    threading.Thread(target=run, daemon=True).start()
