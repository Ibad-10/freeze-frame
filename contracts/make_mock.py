"""Write contract mock files. Data here is SYNTHETIC, for UI development only."""
import json, math, random
from pathlib import Path

random.seed(7)
out = Path(__file__).parent / "mock"
out.mkdir(exist_ok=True)

HOME = [(5, 34), (25, 12), (22, 28), (22, 40), (25, 56), (40, 20), (38, 34), (40, 48), (58, 14), (60, 34), (58, 54)]
AWAY = [(100, 34), (80, 12), (83, 28), (83, 40), (80, 56), (65, 20), (67, 34), (65, 48), (47, 14), (45, 34), (47, 54)]
NAMES_H = ["Home GK", "Home RB", "Home CB", "Home CB", "Home LB", "Home CM", "Home DM", "Home CM", "Home RW", "Home ST", "Home LW"]
NAMES_A = [n.replace("Home", "Away") for n in NAMES_H]


def frame(t):
    ps = []
    for i, ((x, y), n) in enumerate(zip(HOME, NAMES_H)):
        ps.append(dict(id=f"#P{i+1}", name=n, num=i + 1, team="home",
                       x=round(x + 6 * math.sin(t / 7 + i), 2), y=round(y + 3 * math.cos(t / 5 + i), 2),
                       speed=round(abs(4 * math.cos(t / 3 + i)), 2), visible=True))
    for i, ((x, y), n) in enumerate(zip(AWAY, NAMES_A)):
        ps.append(dict(id=f"#P{i+12}", name=n, num=i + 1, team="away",
                       x=round(x + 6 * math.sin(t / 6 + i), 2), y=round(y + 3 * math.cos(t / 4 + i), 2),
                       speed=round(abs(4 * math.sin(t / 3 + i)), 2), visible=i % 5 != 0))
    return dict(t=round(t, 1), clock=f"{int(t // 60):02d}:{int(t % 60):02d}", period=1,
                score=dict(home=0, away=0), ball=dict(x=round(52 + 30 * math.sin(t / 9), 2), y=round(34 + 20 * math.sin(t / 4), 2)),
                players=ps)


frames = [frame(600 + i / 10) for i in range(600)]
fz = frames[300]
moment = dict(moment_id="m_demo1", t=fz["t"], kind="line_gap", title="Gap between the centre-backs", freeze_frame=fz,
              beats=[dict(beat=1, say="Watch the gap between three and four.",
                          draw=[dict(type="link", refs=["#P3", "#P4"], label="11.4 m", color="danger", why_id="w_1")]),
                     dict(beat=2, say="Their nine attacks it, and he is onside.",
                          draw=[dict(type="run_arrow", refs=["#P21"], points=[[45, 34], [30, 33]], color="danger", why_id="w_2"),
                                dict(type="line", refs=["#P3"], points=[[22, 0], [22, 68]], label="offside line", color="neutral", why_id="w_3")]),
                     dict(beat=3, say="Only two stayed behind the ball: three against two.",
                          draw=[dict(type="badge", refs=["#P21"], label="3 v 2", color="danger", why_id="w_4"),
                                dict(type="ring", refs=["#P3", "#P4"], color="safe", why_id="w_4")])],
              chips=["What if #P4 stepped across?", "Who was tired?"], trace_url="https://cloud.langfuse.com/", verified=True)

W, H = 21, 14
def grid(shift):
    return [round(1 / (1 + math.exp(-((c / W) * 105 - 52 + shift) / 8)), 3) for r in range(H) for c in range(W)]

files = {
    "match.json": dict(match_id="mock", title="MOCK: Home v Away", home=dict(name="Home FC", short="HOM", color="#ffffff"),
                       away=dict(name="Away FC", short="AWY", color="#e63946"), source="statsbomb", is_replay=True, duration_s=5700,
                       moments_index=[dict(moment_id="m_demo1", t=fz["t"], kind="line_gap", title="Gap between the centre-backs")]),
    "frames.json": frames,
    "moment.json": moment,
    "whatif.json": dict(n_rollouts=10000, containers=40, gpu="L4", ms=1840,
                        before=dict(p_concede=0.31, control=dict(w=W, h=H, cells=grid(0))),
                        after=dict(p_concede=0.12, control=dict(w=W, h=H, cells=grid(-8))),
                        say="Four steps across, the lane shuts: chance of conceding falls from 31% to 12%.", trace_url="https://cloud.langfuse.com/"),
    "load.json": dict(window_min=5, metric="load index", players=[
        dict(id=f"#P{i}", name=n, team="home", series=[round(100 - k * random.uniform(0, 3), 1) for k in range(14)],
             baseline=100, now=0, pct_change=0, red_zone=False, note="") for i, n in enumerate(NAMES_H, 1)]),
    "ask.json": dict(answer="#P6 covered the most ground in the last 10 minutes.", code="df.groupby('id').dist.sum()",
                     sandbox=dict(ms=900, exit_code=0), rows=[{"id": "#P6", "dist_m": 1210}],
                     draw=[dict(type="spotlight", refs=["#P6"], why_id="w_5")], trace_url="https://cloud.langfuse.com/"),
    "why.json": dict(why_id="w_1", claim="Gap #P3-#P4 = 11.4 m", refs=["#P3", "#P4"],
                     sql="SELECT ... FROM frames WHERE t = 630 AND id IN ('#P3','#P4')", computed=11.38, claimed=11.4,
                     tolerance=0.3, verified=True, model="pitch_control_v1", langfuse_url="https://cloud.langfuse.com/"),
    "video.json": dict(clip_url="", fps=25, gpu_containers=10, frames_processed=750, ms=42000, rows_url="", status="done",
                       overlay_frames=[dict(frame=f, players=[dict(track_id=k, team="home" if k < 11 else "away",
                                                                   px=200 + 60 * k + f, py=400 + 10 * (k % 5), x=10 + 4 * k, y=34) for k in range(22)])
                                       for f in range(0, 50, 5)]),
}
for k in files.values():
    if isinstance(k, dict):
        k["_synthetic"] = True
for name, data in files.items():
    (out / name).write_text(json.dumps(data), encoding="utf8")
print("wrote", list(files))
