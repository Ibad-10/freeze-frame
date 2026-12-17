"""Run the deployed what-if on every real fixture frame and rank them for demo curation.

python scan_moments.py -> fixtures/whatif_scan.json (sorted by size of the drop in p_concede)
"""
import json
import os

import client

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    items = json.load(open(os.path.join(HERE, "fixtures", "real_frames.json")))
    rows = []
    for it in items:
        f, att = it["frame"], it["shot_team"]
        mv = client.defender_onto_ball(f, att)
        w = client.post("/whatif", {"frame": f, "prev_frame": it["prev_frame"], "attacking": att,
                                    "moves": mv, "n": 10000})
        rows.append({"label": it["label"], "t": f["t"], "attacking": att, "moves": mv,
                     "before": w["before"]["p_concede"], "after": w["after"]["p_concede"],
                     "delta_ci95": w["delta"]["ci95"], "baseline": w["baseline"]["p_concede"],
                     "ms": w["ms"], "containers": w["containers"]})
        print(rows[-1]["label"], rows[-1]["before"], "->", rows[-1]["after"], w["ms"], "ms")
    rows.sort(key=lambda r: r["after"] - r["before"])
    json.dump(rows, open(os.path.join(HERE, "fixtures", "whatif_scan.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
