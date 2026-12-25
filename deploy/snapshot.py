"""Freeze the live API into static files, so the website runs with no Modal, no GPU and no database.

    .venv/Scripts/python deploy/snapshot.py <raw_dir> [--live]

--live asks the deployed API for what only it can make (moment scripts, what-if runs, voice clips it already
recorded) and keeps the replies in raw_dir. Without it, the script reuses raw_dir. Everything else is computed
here from data/out. A commentary line that was never recorded stays a caption, so this never buys new voice.
Free-form Ask answers are left out on purpose: they are not verified, and many were wrong when checked.
Output: web/public/snapshot.
"""
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
RAW = Path(sys.argv[1])
RAW.mkdir(parents=True, exist_ok=True)
SITE = ROOT / "web" / "public" / "snapshot"
OUT = RAW / "out"  # built here, then swapped in, so a failed run leaves the site alone
API = "https://ibad-10--freeze-frame-api-web.us-east.modal.run"
TTS = ROOT / "api" / "cache" / "tts"
STEP_S = 60  # one player profile per match minute


def load(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


def http(path, body=None, timeout=90):
    req = urllib.request.Request(f"{API}{path}", None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def saved_move(moment):
    """The defender the page tells fans to drag, moved up to 6 m towards the next man in the line (or the ball)."""
    at = {p["id"]: p for p in moment["freeze_frame"]["players"]}
    draws = [d for b in moment["beats"] for d in b["draw"]]
    line = next((d["refs"] for d in draws if d["type"] in ("link", "line", "gap") and d["refs"][:1] and d["refs"][0] in at), None)
    refs = line or next(d["refs"] for d in draws if d["refs"] and d["refs"][0] in at)
    a = at[refs[0]]
    b = at.get(refs[1]) if line and len(refs) > 1 else None
    b = b or moment["freeze_frame"]["ball"]
    dist = math.hypot(b["x"] - a["x"], b["y"] - a["y"]) or 1
    k = min(6, dist * .45) / dist
    return dict(id=a["id"], x=round(a["x"] + (b["x"] - a["x"]) * k, 2), y=round(a["y"] + (b["y"] - a["y"]) * k, 2))


def fetch_live():
    match = json.loads(http("/api/match"))
    ids = [m["moment_id"] for m in match["moments_index"]]
    with ThreadPoolExecutor(4) as pool:
        moments = dict(zip(ids, pool.map(lambda i: json.loads(http(f"/api/moment/{i}")), ids)))

        def keep(fn):
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                print("skipped:", str(e)[:120])

        def whatif(i):
            move = saved_move(moments[i])
            return dict(move=move, result=json.loads(http("/api/whatif", dict(moment_id=i, moves=[move]))))

        runs = pool.map(lambda i: keep(lambda: whatif(i)), ids)
        whys = sorted({d["why_id"] for m in moments.values() for b in m["beats"] for d in b["draw"] if d.get("why_id")})
        evidence = pool.map(lambda w: keep(lambda: json.loads(http(f"/api/why/{w}"))), whys)
        out = {"match.json": match, "moments.json": moments, "load.json": json.loads(http("/api/load")),
               "whatif.json": {i: r for i, r in zip(ids, runs) if r and not r["result"].get("_synthetic")},
               "why.json": {w: e for w, e in zip(whys, evidence) if e}}
    for name, value in out.items():
        (RAW / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        print("live", name, len(value))


def write(name, value):
    f = OUT / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")


wanted = set()


def held(name):
    """Path of a recorded clip file: local cache, then raw_dir, then (with --live) the server's own cache."""
    for f in (TTS / name, RAW / name):
        if f.exists():
            return f
    if "--live" in sys.argv:
        try:
            (RAW / name).write_bytes(http(f"/api/audio/{name}"))
            return RAW / name
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    return None


def same_as_live(lines, a, b):
    """The deployed API must say the same lines, or the voice clips would not match the captions."""
    live = json.loads(http(f"/api/commentary?match_id=3943043&from_t={a}&to_t={b}"))
    mine = [l for l in lines if a <= l["t"] < b]
    assert [(l["t"], l["say"], l["refs"]) for l in live] == [(l["t"], l["say"], l["refs"]) for l in mine], (live[:2], mine[:2])


def audio(url):
    """/api/audio/x.mp3 -> /snapshot/audio/x.mp3 when we hold the clip, else None."""
    name = (url or "").rsplit("/", 1)[-1]
    if not name or not held(name):
        return None
    wanted.add(name)
    return f"/snapshot/audio/{name}"


def clip(voice, model, text):
    """A line that was recorded before, by the same key api/tts.py and api/commentary.py use."""
    k = hashlib.sha256(f"{voice}|{model}|{text}".encode()).hexdigest()[:20]
    url = audio(f"{k}.mp3")
    words = url and held(f"{k}.json")
    return dict(audio_url=url, word_times=json.loads(words.read_text())) if words else {}


def build():
    match, moments, whys = load("match.json"), load("moments.json"), load("why.json")
    for k in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        os.environ[k] = ""
    os.environ["SOURCE"] = "statsbomb"
    sys.path.insert(0, str(ROOT / "api"))
    import config

    config.CACHE = RAW / "cache"  # keep the real evidence log untouched
    config.CACHE.mkdir(exist_ok=True)
    import ch
    import commentary
    import data
    import player
    import tts
    from agent import verifier

    # No database: player.py has pandas versions of its queries, forecasts use local numpy, and the events are on disk.
    ch._client, ch._state["mode"] = None, "degraded-error"
    player._remote_forecast = lambda *a: None
    st = data.store()
    assert st.match_id == match["match_id"] and st.t1 == match["duration_s"], "data/out is not the deployed match"
    short = json.loads((ROOT / "web/public/players/players_3943043.json").read_text(encoding="utf-8"))
    for p in match["roster"]:
        p["short_name"] = short.get(p["id"], p)["name"]
    st.names = {p["id"]: dict(short_name=p["short_name"], full_name=p["full_name"], country=p["country"]) for p in match["roster"]}
    st.positions = {p["id"]: p["position"] for p in match["roster"]}
    ev = st.events.sort_values("idx")
    ev = [[None if v != v else v for v in row] for row in ev[["t", "type", "pid", "outcome", "team_side"]].astype(object).values.tolist()]
    rows = [(*a, *b) for a, b in zip(ev, [(e[2], e[1]) for e in ev[1:]] + [(None, None)])]  # commentary.SQL, from the same events on disk
    events = SimpleNamespace(query=lambda sql, parameters=None: SimpleNamespace(result_rows=rows))
    commentary.ch = SimpleNamespace(client=lambda: events)
    commentary._names = lambda m: {i: n["short_name"] for i, n in st.names.items()}
    lines = {m: commentary.build(m) for m in (st.match_id, "2e57b9_0")}

    if "--live" in sys.argv:
        same_as_live(lines[st.match_id], 0, 60)
        same_as_live(lines[st.match_id], 1320, 1380)

    if OUT.exists():
        shutil.rmtree(OUT)
    write("match.json", match)
    write("load.json", load("load.json"))
    write("whatif.json", load("whatif.json"))
    for i, m in moments.items():
        for b in m["beats"]:
            b["audio_url"] = audio(b.get("audio_url"))
        write(f"moments/{i}.json", m)

    for m, ls in lines.items():
        assert ls, f"no commentary for {m}"
        with ThreadPoolExecutor(8) as pool:
            ls = [{**l, **c} for l, c in zip(ls, pool.map(lambda l: clip(commentary.VOICE, commentary.MODEL, l["say"]), ls))]
        write(f"commentary/{m}.json", ls)
        print("commentary", m, len(ls), "lines,", sum("audio_url" in l for l in ls), "voiced")

    # Frames: one file a minute, ten rows a second. Row: period, home, away, ball x, ball y, then per player: index, x, y, speed, visible.
    who = [dict(id=i, name=p["name"], num=p["num"], team=p["team"]) for i, p in sorted(st.pinfo.items())]
    index = {p["id"]: n for n, p in enumerate(who)}
    cm = lambda v: round(v * 100)  # noqa: E731
    for minute in range(int(st.t1 // 60) + 1):
        rows = []
        for k in range(minute * 600, min(minute * 600 + 600, round(st.t1 * 10) + 1)):
            f = st.frame(k / 10)
            row = [f["period"], f["score"]["home"], f["score"]["away"], cm(f["ball"]["x"]), cm(f["ball"]["y"])]
            for p in f["players"]:
                row += [index[p["id"]], cm(p["x"]), cm(p["y"]), cm(p["speed"]), int(p["visible"])]
            rows.append(row)
        write(f"frames/{minute}.json", rows)
    write("players.json", who)

    full = st.df
    for pid in st.pinfo:
        st.df = full[full["id"] == pid]
        first = int(st.df["tick"].min() / 10 // STEP_S) * STEP_S
        profiles = {}
        for t in range(first, int(st.t1) + 1, STEP_S):
            p = player.monitor(pid, t)
            why = verifier.why(p["why_id"])
            if why:
                whys[p["why_id"]] = why
            profiles[t // STEP_S] = p
        write(f"player/{pid[1:]}.json", profiles)
    st.df = full
    write("why.json", whys)

    answers = {}
    for line in (ROOT / "ask" / "cache" / "answers.jsonl").read_text(encoding="utf-8").splitlines():
        a = json.loads(line)
        if a["match_id"] == st.match_id and a.get("verified"):
            a["audio_url"] = audio(a.get("audio_url"))
            answers.setdefault(a["id"], []).append(a)
    write("player_asks.json", answers)

    # Lines the video tab speaks, keyed by text.
    texts = {b["say"] for m in json.loads((ROOT / "web/public/video/moments.json").read_text(encoding="utf-8")) for b in m["beats"]}
    v = json.loads((ROOT / "web/public/video/video.json").read_text(encoding="utf-8"))
    at = {p["track_id"]: p for f in v["overlay_frames"] if f["frame"] == round(9.5 * v["fps"]) for p in f["players"]}
    gap = f"{math.hypot(at[24]['x'] - at[9]['x'], at[24]['y'] - at[9]['y']):.1f}"
    texts |= {"Stop it there! Watch these two defenders... look at the space between them.",
              f"That gap is {gap} metres. {gap} metres! And the runner is already level. That's a goal waiting to happen."}
    speech = {}
    for text in texts:
        c = clip(tts.voice_id(), tts.MODEL, text)
        if not c and "--live" in sys.argv:
            r = json.loads(http("/api/ask/speak", dict(text=text)))
            c = dict(audio_url=audio(r.get("audio_url")), word_times=[dict(word=w["w"], start_s=w["start"]) for w in r["words"]])
        if c.get("audio_url"):
            speech[text] = c
    write("speech.json", speech)
    print("video lines voiced", len(speech), "of", len(texts))

    (OUT / "audio").mkdir()

    def shrink(name):  # speech at 64 kbit/s mono: half the size, no audible loss
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(held(name)), "-ac", "1", "-b:a", "64k", str(OUT / "audio" / name)], check=True)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(shrink, sorted(wanted)))
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(OUT, SITE)
    files = [f for f in SITE.rglob("*") if f.is_file()]
    print(len(files), "files,", round(sum(f.stat().st_size for f in files) / 1e6, 1), "MB,", len(wanted), "voice clips")


if "--live" in sys.argv and not (RAW / "match.json").exists():
    fetch_live()
build()
