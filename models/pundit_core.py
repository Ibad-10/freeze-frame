"""Pundit prompt, server-side checks and template fallback. Pure python."""
import json
import re

ID_RE = re.compile(r"#[A-Z]+\d*")
NUM_RE = re.compile(r"(?<![\w#])\d+(?:\.\d+)?")
MAX_WORDS = 25

SYSTEM = (
    "You are a live football TV pundit on a fan second-screen. You get a numbered scene list. "
    "Reply with one or two short spoken-style sentences, 25 words or fewer in total. "
    "Refer to players only by their ids exactly as written in the scene, for example #P4. "
    "Never use names, never invent ids, and only use numbers that appear in the scene. "
    "Say what matters tactically right now: gaps, runs, pressure, tired legs. No preamble, no lists."
)


def scene_text(scene):
    if isinstance(scene, (list, tuple)):
        return "\n".join(str(s) for s in scene)
    return str(scene or "")


def scene_ids(scene):
    return set(ID_RE.findall(scene_text(scene)))


def _numbers(text):
    return {_norm(n) for n in NUM_RE.findall(ID_RE.sub(" ", text))}


def _norm(n):
    try:
        f = float(n)
    except ValueError:
        return n
    return f"{f:g}"


def clean(text):
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = text.replace("**", "").strip().strip('"').strip()
    return " ".join(text.split())


def check(text, scene):
    """Return (ok, refs, reason). Every id must exist, every number must be in the scene."""
    allowed = scene_ids(scene)
    refs = list(dict.fromkeys(ID_RE.findall(text)))
    bad = [r for r in refs if r not in allowed]
    if not text:
        return False, refs, "empty"
    if bad:
        return False, refs, f"unknown ids {bad}"
    extra = _numbers(text) - _numbers(scene_text(scene))
    if extra:
        return False, refs, f"numbers not in scene {sorted(extra)}"
    if len(text.split()) > MAX_WORDS:
        return False, refs, "too long"
    if re.search(r"#(?![A-Z]+\d)", text) or not text.rstrip().endswith((".", "!", "?")):
        return False, refs, "incomplete sentence"
    return True, refs, "ok"


def template(scene):
    """Deterministic fallback built only from items in the scene list."""
    lines = [l.strip() for l in scene_text(scene).splitlines() if l.strip()]
    for l in lines:
        m = re.search(r"gap\s+(#P\d+)\s*-\s*(#P\d+)\s*=\s*([\d.]+)\s*m", l)
        if m:
            a, b, d = m.groups()
            return f"Look at the space between {a} and {b}, {d} m. Someone has to step across.", [a, b]
    for l in lines:
        m = re.match(r"(#P\d+)\s+(home|away)", l)
        if m:
            return f"Keep an eye on {m.group(1)} here.", [m.group(1)]
    return "Big moment here, watch the shape.", []


def parse_reply(content):
    """Accept either plain text or JSON mode output {"line": "..."}."""
    content = (content or "").strip()
    if content.startswith("{"):
        try:
            d = json.loads(content)
            return str(d.get("line") or d.get("text") or "")
        except (ValueError, AttributeError):
            pass
    return content


def messages(scene, retry_reason=None, json_mode=False):
    user = "Scene:\n" + scene_text(scene)
    if json_mode:
        user += '\n\nReply as JSON: {"line": "<your spoken line>"}'
    if retry_reason:
        user += f"\n\nYour last line was rejected ({retry_reason}). Use only ids and numbers from the scene, 25 words max."
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
