"""ElevenLabs Flash voice with timestamps. Cached on disk by text hash (never the same line twice),
rate-limited to one request every 3 s, with a daily character budget shared with commentary.py."""
import base64
import hashlib
import json
import logging
import os
import threading
import time

import httpx

import config
from agent import tracing

log = logging.getLogger("tts")
DIR = config.CACHE / "tts"
DIR.mkdir(exist_ok=True)
MODEL = "eleven_flash_v2_5"
DEFAULT_VOICE = "JBFqnCBsd6RMkjVDRZzb"
MIN_GAP_S = 3.0
DAILY_CHARS = int(os.getenv("TTS_DAILY_CHARS", "60000"))  # per container; one full match of commentary is about 38,000
_lock = threading.Lock()
_last = {"t": 0.0}
_stats = {"requests": 0, "cache_hits": 0}
_spent = {"day": None, "chars": 0}
_spent_lock = threading.Lock()


def spend(text: str) -> bool:
    """Take the line's characters from today's budget (UTC). False when they don't fit."""
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with _spent_lock:
        if _spent["day"] != today:
            _spent.update(day=today, chars=0)
        if _spent["chars"] + len(text) > DAILY_CHARS:
            log.warning("daily voice budget of %d characters reached", DAILY_CHARS)
            return False
        _spent["chars"] += len(text)
        return True


def refund(text: str):
    """Give the characters back when ElevenLabs returned no audio, so an outage can't use up the day."""
    with _spent_lock:
        _spent["chars"] = max(0, _spent["chars"] - len(text))


def voice_id():
    return config.env("ELEVENLABS_VOICE_ID") or DEFAULT_VOICE


def _key(text):
    return hashlib.sha256(f"{voice_id()}|{MODEL}|{text}".encode()).hexdigest()[:20]


def _words(alignment: dict):
    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    out, cur, st = [], "", None
    for c, s in zip(chars, starts):
        if c.isspace():
            if cur:
                out.append(dict(word=cur, start_s=round(st, 3)))
            cur, st = "", None
        else:
            if not cur:
                st = s
            cur += c
    if cur:
        out.append(dict(word=cur, start_s=round(st, 3)))
    return out


def speak(text: str):
    """Return {audio_url, word_times} or None. Disk cache first; one network call per unique line."""
    if not text or not config.env("ELEVENLABS_API_KEY"):
        return None
    k = _key(text)
    mp3, meta = DIR / f"{k}.mp3", DIR / f"{k}.json"
    if mp3.exists() and meta.exists():
        _stats["cache_hits"] += 1
        return dict(audio_url=f"/api/audio/{k}.mp3", word_times=json.loads(meta.read_text()))
    with _lock:
        if mp3.exists() and meta.exists():
            _stats["cache_hits"] += 1
            return dict(audio_url=f"/api/audio/{k}.mp3", word_times=json.loads(meta.read_text()))
        if not spend(text):
            return None
        wait = _last["t"] + MIN_GAP_S - time.time()
        if wait > 0:
            time.sleep(wait)
        _last["t"] = time.time()
        with tracing.span("tts", input={"text": text, "model": MODEL}) as sp:
            try:
                r = httpx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id()}/with-timestamps",
                               headers={"xi-api-key": config.env("ELEVENLABS_API_KEY")},
                               params={"output_format": "mp3_44100_128"},
                               json={"text": text, "model_id": MODEL}, timeout=30)
                _stats["requests"] += 1
                r.raise_for_status()
                j = r.json()
            except Exception as e:  # noqa: BLE001
                log.warning("tts failed: %s", str(e)[:200])
                refund(text)
                sp.update(output={"error": str(e)[:200]})
                return None
            mp3.write_bytes(base64.b64decode(j["audio_base64"]))
            wt = _words(j.get("alignment") or j.get("normalized_alignment") or {})
            meta.write_text(json.dumps(wt))
            sp.update(output={"words": len(wt), "cached_as": k})
    return dict(audio_url=f"/api/audio/{k}.mp3", word_times=wt)


def attach(moment: dict) -> dict:
    for b in moment.get("beats", []):
        if b.get("audio_url"):
            continue
        v = speak(b.get("say", ""))
        if v:
            b.update(v)
    return moment


def stats():
    return dict(_stats, cached_lines=len(list(DIR.glob("*.mp3"))))
