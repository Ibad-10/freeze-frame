"""Claude pundit: numbered scene list in, strict `draw_script` tool call out, verified before it is shown.

Flow: scene (from ClickHouse rows) -> Claude -> verifier -> one re-prompt on failure -> template fallback.
"""
import json
import logging
import re
import threading
import time

import config
import data
import moments
from agent import llm, tracing, verifier

log = logging.getLogger("analyst")

METRICS = {  # claim metric -> (verifier kind, extra builder from moment facts)
    "distance": ("distance", lambda f: {}),
    "speed": ("speed", lambda f: {}),
    "behind_ball": ("count", lambda f: {"what": "behind_ball", "team": f.get("losing", "home")}),
    "attackers_ahead": ("count", lambda f: {"what": "attackers_ahead", "team": f.get("losing", "home")}),
    "pressers": ("count", lambda f: {"what": "pressers", "team": f.get("pressing", "home"),
                                     "carrier": f.get("carrier", ""), "window_s": f.get("window_s", 5.0)}),
    "first_press_time": ("time", lambda f: {"team": f.get("pressing", "home"), "carrier": f.get("carrier", ""),
                                            "window_s": f.get("window_s", 5.0)}),
}

NUM = {"type": "number"}
TOOL = {
    "name": "draw_script",
    "description": "Return the pundit's spoken beats and the on-pitch drawings for this frozen moment.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "beats", "chips"],
        "properties": {
            "title": {"type": "string", "description": "Short headline, max 8 words, no numbers unless claimed."},
            "chips": {"type": "array", "items": {"type": "string"},
                      "description": "2 follow-up questions a fan could tap, e.g. 'What if #P5 stepped across?'"},
            "beats": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["beat", "say", "draw"],
                    "properties": {
                        "beat": {"type": "integer"},
                        "say": {"type": "string", "description": "One spoken sentence, max 20 words."},
                        "draw": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "required": ["type", "refs", "label", "points", "color", "claim"],
                                "properties": {
                                    "type": {"type": "string", "enum": verifier.DRAW_TYPES},
                                    "refs": {"type": "array", "items": {"type": "string"}},
                                    "label": {"type": ["string", "null"]},
                                    "points": {"anyOf": [{"type": "null"}, {"type": "array", "items": {
                                        "type": "array", "items": NUM}}]},
                                    "color": {"anyOf": [{"type": "null"},
                                                        {"type": "string", "enum": ["danger", "safe", "neutral"]}]},
                                    "claim": {"anyOf": [{"type": "null"}, {
                                        "type": "object", "additionalProperties": False,
                                        "required": ["metric", "refs", "value"],
                                        "properties": {"metric": {"type": "string", "enum": list(METRICS)},
                                                       "refs": {"type": "array", "items": {"type": "string"}},
                                                       "value": NUM}}]},
                                },
                            },
                        },
                    },
                },
            },
        },
    },
}

SYSTEM = """You are a sharp, warm TV football pundit on a fan second-screen. A moment is frozen on the pitch.
Explain it in 2-3 beats. Each beat is one short spoken sentence plus the drawings that land while it is said.
Rules:
- Call the tool draw_script exactly once. Do not answer in plain text.
- `refs` may contain ONLY player ids (#P<n>) and the ball (#B) from the scene list. Never put #G/#L/#R/#D/#C
  fact ids in refs, and never invent ids.
- In `say`, refer to players by the spoken name given in the scene (never say '#P4').
- Every number you say or put in a label must come from the scene list, and must be attached as a `claim`
  on a drawing in the same beat (metric, refs, value). Distances in metres to 1 decimal place.
- Only claim numbers that appear in the fact lines (#G, #R, #D, #C) or a player's speed. Never compute new
  distances yourself (no player-to-ball distances). Goalkeepers are not counted in behind_ball counts.
- Pitch coordinates are metres: x 0-105 (home attacks to the right), y 0-68.
- Never mention injuries or predict them; talk about "load" instead. No betting talk.
- Draw types: ring, spotlight, link (two refs), run_arrow/pass_arrow/ghost_run (points [[x,y],...]), zone (points polygon),
  line (points [[x1,y1],[x2,y2]]), countdown (label like '5 s'), badge (label like '3 v 2').
- The title must agree with the beats: name the team that is actually doing it (home/away as in the scene).
- Colors: danger for the threat, safe for the defenders doing it right, neutral otherwise."""


KNOWN_AS = {"Robin Aime Robert Le Normand": "Le Normand", "Rodrigo Hernández Cascante": "Rodri",
            "Álvaro Borja Morata Martín": "Morata", "Fabián Ruiz Peña": "Fabián", "Lamine Yamal Nasraoui Ebana": "Yamal",
            "Nicholas Williams Arthuer": "Nico Williams", "José Ignacio Fernández Iglesias": "Nacho",
            "Unai Simón Mendibil": "Unai Simón", "Daniel Olmo Carvajal": "Dani Olmo", "Mikel Merino Zazón": "Merino",
            "Trent Alexander-Arnold": "Alexander-Arnold"}


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def spoken(st, pid: str) -> str:
    inf = st.pinfo.get(pid, {})
    short = (getattr(st, "names", {}) or {}).get(pid, {}).get("short_name")
    if short:
        return str(short)
    name = str(inf.get("name") or "")
    if name in KNOWN_AS:
        return KNOWN_AS[name]
    if name and not re.match(r"^(home|away|team|player)\b", name, re.I) and not name.startswith("#"):
        parts = name.split()
        if len(parts) >= 3 and inf.get("team") == "home" and st.source == "statsbomb":
            return parts[1]
        return parts[-1] if len(parts) > 1 else name
    return f"the {inf.get('team', '')} number {inf.get('num', '')}".replace("  ", " ")


def names_for_ids(st, text: str) -> str:
    """Fans never see raw ids: '#P5' becomes the spoken name."""
    return re.sub(r"#P\d+", lambda m: spoken(st, m.group(0)) if m.group(0) in st.pinfo else m.group(0), text or "")


def scene(moment: dict, frame: dict, st) -> tuple:
    lines, ids = [], {"#B"}
    f = moment["facts"]
    for p in frame["players"]:
        ids.add(p["id"])
        lines.append(f"{p['id']} {p['team']} \"{spoken(st, p['id'])}\" num={p['num']} x={p['x']:.1f} y={p['y']:.1f} "
                     f"speed={p['speed']:.1f}{'' if p['visible'] else ' (estimated)'}")
    lines.append(f"#B ball x={frame['ball']['x']:.1f} y={frame['ball']['y']:.1f}")
    k = moment["kind"]
    if k == "line_gap":
        a, b = f["pair"]
        lines.append(f"#G1 back-line gap ({f['defending']} defending) {a}-{b} = {f['gap_m']:.1f} m (metric distance)")
        lines.append(f"#L1 last line ({f['defending']}) x={f['line_x']:.1f}, line ids {' '.join(f['line_ids'])}")
        if f.get("runner"):
            r = f["runner"]
            lines.append(f"#R1 runner level with the line {r['id']} speed={r['speed']:.1f} m/s (metric speed)")
    elif k == "rest_defence":
        lines.append(f"#D1 {f['losing']} just lost the ball. Behind the ball: {f['behind']} ({' '.join(f['behind_ids'])}) "
                     f"(metric behind_ball)")
        lines.append(f"#D2 opposing attackers goal-side of the ball: {f['attackers']} ({' '.join(f['attacker_ids'])}) "
                     f"(metric attackers_ahead)")
    elif k == "counter_press":
        lines.append(f"#C1 {f['pressing']} lost the ball to {f['carrier']} and counter-pressed: max {f['n_pressers']} "
                     f"players within 5 m of the carrier inside {f['window_s']:.0f} s (metric pressers, refs [{f['carrier']}])")
        if f.get("first_s") is not None:
            lines.append(f"#C2 first presser within 5 m after {f['first_s']:.1f} s (metric first_press_time, refs [{f['carrier']}])")
        lines.append(f"#C3 pressers: {' '.join(f['presser_ids'])}")
    return "\n".join(lines), ids


def scene_lite(frame: dict, st) -> tuple:
    """Numbered scene list for a live frame (no detector facts): players, ball and the back-line gaps."""
    lines, ids = [], {"#B"}
    for p in frame["players"]:
        ids.add(p["id"])
        lines.append(f"{p['id']} {p['team']} x={p['x']:.1f} y={p['y']:.1f} speed={p['speed']:.1f}")
    lines.append(f"#B ball x={frame['ball']['x']:.1f} y={frame['ball']['y']:.1f}")
    import pandas as pd

    rows = pd.DataFrame(frame["players"])
    gk = moments.goalkeepers(st)
    n = 1
    for team in ("home", "away"):
        g = moments.line_gap(rows, team, gk) if len(rows) else {}
        if g:
            lines.append(f"#G{n} gap {g['pair'][0]}-{g['pair'][1]} = {g['gap_m']:.1f} m ({team} back line)")
            n += 1
    return "\n".join(lines), ids


def template(moment: dict, frame: dict, st) -> dict:
    """Fallback script built only from computed numbers."""
    f, k = moment["facts"], moment["kind"]
    beats = []
    if k == "line_gap":
        a, b = f["pair"]
        beats.append(dict(beat=1, say=f"Look at the space between {spoken(st, a)} and {spoken(st, b)}: {f['gap_m']:.1f} metres.",
                          draw=[dict(type="link", refs=[a, b], label=f"{f['gap_m']:.1f} m", color="danger",
                                     claim=dict(metric="distance", refs=[a, b], value=round(f["gap_m"], 1)))]))
        lx = round(f["line_x"], 1)
        d2 = [dict(type="line", refs=f["line_ids"][:1], points=[[lx, 0], [lx, 68]], label="last line", color="neutral")]
        say2 = "And there's a runner level with the last line."
        if f.get("runner"):
            r = f["runner"]
            d2.insert(0, dict(type="spotlight", refs=[r["id"]], label=f"{r['speed']:.1f} m/s", color="danger",
                              claim=dict(metric="speed", refs=[r["id"]], value=round(r["speed"], 1))))
            say2 = f"{cap(spoken(st, r['id']))} is level with the line, moving at {r['speed']:.1f} metres a second."
        beats.append(dict(beat=2, say=say2, draw=d2))
    elif k == "rest_defence":
        beats.append(dict(beat=1, say=f"Ball lost, and only {f['behind']} {f['losing']} players are behind it.",
                          draw=[dict(type="ring", refs=f["behind_ids"] or [], color="safe",
                                     claim=dict(metric="behind_ball", refs=f["behind_ids"], value=f["behind"]))]))
        beats.append(dict(beat=2, say=f"They face {f['attackers']} attackers goal-side of the ball.",
                          draw=[dict(type="ring", refs=f["attacker_ids"], color="danger",
                                     claim=dict(metric="attackers_ahead", refs=f["attacker_ids"], value=f["attackers"])),
                                dict(type="badge", refs=f["attacker_ids"][:1], label=f"{f['attackers']} v {f['behind']}",
                                     color="danger")]))
    elif k == "counter_press":
        c = f["carrier"]
        beats.append(dict(beat=1, say=f"{cap(spoken(st, c))} wins it back, and the {f['pressing']} side swarm him.",
                          draw=[dict(type="spotlight", refs=[c], color="neutral")]))
        d = [dict(type="ring", refs=f["presser_ids"], color="danger",
                  claim=dict(metric="pressers", refs=[c], value=f["n_pressers"])),
             dict(type="countdown", refs=[c], label=f"{f['window_s']:.0f} s", color="neutral")]
        beats.append(dict(beat=2, say=f"{f['n_pressers']} players get within five metres inside five seconds.", draw=d))
    for b in beats:
        for d in b["draw"]:
            d.setdefault("label", None)
            d.setdefault("points", None)
            d.setdefault("color", None)
            d.setdefault("claim", None)
    chips = []
    refs = [d["refs"][0] for b in beats for d in b["draw"] if d.get("refs")]
    if refs:
        chips.append(f"What if {refs[0]} stepped across?")
    chips.append("Who is carrying the most load?")
    return dict(title=moment["title"], beats=beats, chips=chips)


def _to_verifier(script: dict, facts: dict) -> dict:
    s = json.loads(json.dumps(script))
    for b in s.get("beats", []):
        for d in b.get("draw", []):
            c = d.get("claim")
            if c and c.get("metric") in METRICS:
                kind, extra = METRICS[c["metric"]]
                refs = c.get("refs") or d.get("refs") or []
                if c["metric"] in ("pressers", "first_press_time"):
                    refs = [facts.get("carrier", "")]
                d["claim"] = dict(kind=kind, refs=refs, value=c.get("value"), extra=extra(facts))
            else:
                d["claim"] = None
    return s


def call_llm(scene_text: str, moment: dict, feedback: str = None) -> dict:
    msgs = [{"role": "user", "content": f"Moment kind: {moment['kind']} at {moment['t']:.1f}s.\nDetector headline: "
                                        f"{moment['title']}\n\nScene list:\n{scene_text}\n\nCall draw_script."}]
    if feedback:
        msgs.append({"role": "assistant", "content": "I will fix the script."})
        msgs.append({"role": "user", "content": f"The verifier rejected your script:\n{feedback}\n"
                                                "Call draw_script again using only scene ids and scene numbers."})
    return llm.call_tool("draw_script", SYSTEM, msgs, TOOL, span_name="llm.pundit")


_running = {}
_lock = threading.Lock()


def analyze(moment: dict, use_claude: bool = True) -> dict:
    """Full moment JSON in the contract shape."""
    st = data.store()
    with tracing.trace("moment.analyze", tags=[st.match_id, moment["kind"], st.source],
                       metadata={"moment_id": moment["moment_id"], "t": moment["t"], "source": st.source},
                       session_id=st.match_id,
                       input={"moment_id": moment["moment_id"], "kind": moment["kind"], "t": moment["t"]}) as tr:
        with tracing.span("feed.replay", input={"t": moment["t"], "source": st.source}) as sp:
            frame = st.frame(moment["t"])
            sp.update(output={"players": len(frame["players"]), "clock": frame["clock"]})
        with tracing.span("model.detect", input={"kind": moment["kind"]}) as sp:
            sp.update(output={"facts": moment["facts"], "score": moment["score"]})
        control = None
        if use_claude:  # the instant template path never waits on a GPU call
            try:
                import models_client

                control = models_client.pitch_control(frame)
            except Exception as e:  # noqa: BLE001
                log.debug("pitch control unavailable: %s", e)
        scene_text, ids = scene(moment, frame, st)
        model, script, result, attempts, errors = "template", None, None, 0, []
        if use_claude and llm.available():
            feedback = None
            for attempts in (1, 2):
                try:
                    raw = call_llm(scene_text, moment, feedback)
                except Exception as e:  # noqa: BLE001
                    log.warning("llm failed: %s", str(e)[:200])
                    errors.append(f"llm: {str(e)[:200]}")
                    break
                with tracing.span("verifier", as_type="guardrail", input={"attempt": attempts, "script": raw}) as sp:
                    result = verifier.verify(_to_verifier(raw, moment["facts"]), ids, moment["t"], st, correct=False)
                    sp.update(output={"ok": result["ok"], "errors": result["errors"]})
                if result["ok"]:
                    model, script = llm.model_name(), result["script"]
                    script.setdefault("title", raw.get("title"))
                    script["chips"] = raw.get("chips") or []
                    break
                errors += result["errors"]
                feedback = "\n".join(result["errors"])
        if script is None:
            tpl = template(moment, frame, st)
            with tracing.span("verifier", as_type="guardrail", input={"attempt": "template", "script": tpl}) as sp:
                result = verifier.verify(_to_verifier(tpl, moment["facts"]), ids, moment["t"], st, correct=True)
                sp.update(output={"ok": result["ok"], "errors": result["errors"]})
            script = result["script"]
            script["chips"] = tpl["chips"]
            model = "template"
        trace_id = tr.trace_id
        script["t"] = moment["t"]
        script = verifier.log_draws(script, moment["moment_id"], model, trace_id, tr.url)
        title = verifier.rewrite_wording(script.get("title") or moment["title"])
        out = dict(moment_id=moment["moment_id"], t=moment["t"], kind=moment["kind"], title=title, freeze_frame=frame,
                   beats=script["beats"], chips=[names_for_ids(st, verifier.rewrite_wording(c)) for c in script.get("chips", [])][:3],
                   trace_url=tr.url, verified=all(b.get("verified", True) for b in script["beats"]),
                   model=model, attempts=attempts, verifier_errors=errors[:6], scene=scene_text)
        out["chip_refs"] = [re.findall(r"#P\d+", c) for c in script.get("chips", [])][:3]
        if control and control.get("cells"):
            out["control"] = {k: control[k] for k in ("w", "h", "cells") if k in control}
        if st.synthetic:
            out["_synthetic"] = True
        tr.update(output={"title": title, "beats": [b["say"] for b in out["beats"]], "model": model,
                          "verified": out["verified"]})
    tracing.flush()
    return out
