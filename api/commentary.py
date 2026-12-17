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


def speak(text: str):
    key = config.env("ELEVENLABS_API_KEY")
    if not key:
        return None
    k = hashlib.sha256(f"{VOICE}|{MODEL}|{text}".encode()).hexdigest()[:20]
    mp3, meta = tts.DIR / f"{k}.mp3", tts.DIR / f"{k}.json"
    if not (mp3.exists() and meta.exists()):
        try:
            r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}/with-timestamps",
                           headers={"xi-api-key": key}, params={"output_format": "mp3_44100_128"},
                           json={"text": text, "model_id": MODEL}, timeout=20)
            r.raise_for_status()
            j = r.json()
        except Exception as e:  # noqa: BLE001
            log.warning("commentary tts failed: %s", str(e)[:160])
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
