"""Manual smoke run: python try_agent.py "#P11" "Is he tired?" 1015.7"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import config  # noqa: E402,F401
from agent import ask_player_agent as a  # noqa: E402

pid, q, t = sys.argv[1], sys.argv[2], float(sys.argv[3])
out = a.ask(pid, q, t, on_step=lambda k, m: print("STEP", k, m, flush=True))
print(json.dumps(out, indent=1, default=str)[:6000])
