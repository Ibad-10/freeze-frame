"""Download raw source files into data/raw/ (cached; re-run is cheap).

Usage: python fetch.py [statsbomb] [metrica] [context]   (no args = statsbomb + metrica)
"""
import json
import sys
import urllib.request
from pathlib import Path

RAW = Path(__file__).parent / "raw"
RAW.mkdir(exist_ok=True)

SB = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
METRICA = "https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1"
FPL = "https://fantasy.premierleague.com/api/bootstrap-static/"
SKC_API = "https://api.github.com/repos/SkillCorner/opendata/contents/data/aggregates"


def get(url: str, dest: Path, force: bool = False) -> Path:
    if dest.exists() and dest.stat().st_size > 0 and not force:
        print(f"cached  {dest.name}")
        return dest
    print(f"fetch   {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "moment-machine-hackathon"})
    with urllib.request.urlopen(req, timeout=120) as r:
        dest.write_bytes(r.read())
    print(f"wrote   {dest.name} ({dest.stat().st_size:,} B)")
    return dest


def find_final() -> int:
    matches = json.loads(get(f"{SB}/matches/55/282.json", RAW / "sb_matches_55_282.json").read_text("utf-8"))
    hits = [m for m in matches
            if m["match_date"] == "2024-07-14"
            and {m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]} == {"Spain", "England"}]
    assert len(hits) == 1, f"expected one Euro 2024 final, found {len(hits)}"
    m = hits[0]
    print(f"final: match_id={m['match_id']} {m['home_team']['home_team_name']} {m['home_score']}-"
          f"{m['away_score']} {m['away_team']['away_team_name']} stage={m['competition_stage']['name']}")
    (RAW / "sb_final_match.json").write_text(json.dumps(m, indent=1), "utf-8")
    return m["match_id"]


def statsbomb():
    mid = find_final()
    for kind in ("events", "three-sixty", "lineups"):
        get(f"{SB}/{kind}/{mid}.json", RAW / f"sb_{kind}_{mid}.json")


def metrica():
    for name in ("Sample_Game_1_RawTrackingData_Home_Team.csv",
                 "Sample_Game_1_RawTrackingData_Away_Team.csv",
                 "Sample_Game_1_RawEventsData.csv"):
        get(f"{METRICA}/{name}", RAW / name)


def context():
    get(FPL, RAW / "fpl_bootstrap_static.json")  # fetched once only, then cached
    listing = json.loads(get(SKC_API, RAW / "skillcorner_aggregates_listing.json").read_text("utf-8"))
    for item in listing:
        if item["type"] == "file" and item.get("download_url"):
            get(item["download_url"], RAW / f"skc_{item['name']}")


if __name__ == "__main__":
    steps = sys.argv[1:] or ["statsbomb", "metrica"]
    for s in steps:
        globals()[s]()
