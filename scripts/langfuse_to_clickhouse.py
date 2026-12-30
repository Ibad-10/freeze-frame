"""Copy Langfuse traces, observations and scores into ClickHouse (lf_* tables).

Langfuse Cloud API: GET /api/public/v2/observations (cursor paged) and GET /api/public/v3/scores.
Traces are derived from root observations (the v1 traces endpoint was removed on 2026-11-16).
Run: .venv/Scripts/python scripts/langfuse_to_clickhouse.py [--since 2026-12-17T00:00:00Z]
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import clickhouse_connect
import httpx

ENV = Path(__file__).resolve().parents[1] / ".env"  # absent in the hosted API, where Modal Secrets set these
for line in ENV.read_text(encoding="utf8").splitlines() if ENV.exists() else ():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

BASE = (os.environ.get("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com").rstrip("/")
AUTH = (os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"])


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def paged(path, params, limit=1000):
    cursor = None
    with httpx.Client(auth=AUTH, timeout=30) as http:
        while True:
            q = dict(params, limit=limit, **({"cursor": cursor} if cursor else {}))
            r = http.get(f"{BASE}{path}", params=q)
            r.raise_for_status()
            body = r.json()
            yield from body.get("data", [])
            cursor = (body.get("meta") or {}).get("cursor")
            if not cursor or not body.get("data"):
                return


def as_text(v):
    return v if isinstance(v, str) else json.dumps(v, default=str) if v is not None else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z"))
    since = ap.parse_args().since

    obs = list(paged("/api/public/v2/observations",
                     {"fields": "core,basic,usage,io,metadata,model", "fromStartTime": since}))
    scores = list(paged("/api/public/v3/scores", {"fromTimestamp": since, "fields": "core,details,subject"}, limit=100))
    for s in scores:  # v3 puts the target under subject
        subj = s.get("subject") or {}
        s["traceId"] = subj.get("id", "") if subj.get("kind") == "trace" else s.get("traceId", "")
        s["observationId"] = subj.get("id", "") if subj.get("kind") == "observation" else ""

    obs_rows, trace_rows, cost = [], [], {}
    for o in obs:
        st, et = ts(o["startTime"]), ts(o.get("endTime"))
        cost[o["traceId"]] = cost.get(o["traceId"], 0.0) + (o.get("totalCost") or 0.0)
        obs_rows.append([o["id"], o["traceId"], o.get("parentObservationId") or "", o.get("name") or "",
                         (o.get("type") or "").lower(), st, et, (et - st).total_seconds() * 1000 if et else 0.0,
                         o.get("model") or "", int(o.get("inputUsage") or 0), int(o.get("outputUsage") or 0),
                         int(o.get("totalUsage") or 0), o.get("level") or "", o.get("statusMessage") or "",
                         as_text(o.get("metadata"))])
    by_trace = {}
    for s in scores:
        by_trace.setdefault(s.get("traceId") or "", {})[s["name"]] = s.get("value")
    for o in obs:
        if not o.get("isRootObservation"):
            continue
        st, et = ts(o["startTime"]), ts(o.get("endTime"))
        md = o.get("metadata") or {}
        tags = md.get("tags") if isinstance(md.get("tags"), list) else []
        trace_rows.append([o["traceId"], o.get("name") or "", st, tags, (et - st).total_seconds() if et else 0.0,
                           cost.get(o["traceId"], 0.0), o.get("sessionId") or "", as_text(md),
                           as_text(o.get("input")), as_text(o.get("output")),
                           json.dumps(by_trace.get(o["traceId"], {}))])
    score_rows = [[s["id"], s.get("traceId") or "", s.get("observationId") or "", s["name"],
                   float(s["value"]) if isinstance(s.get("value"), (int, float)) else 0.0,
                   ts(s["timestamp"]), s.get("comment") or ""] for s in scores]

    ch = clickhouse_connect.get_client(host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT", 8443)),
                                       username=os.environ.get("CLICKHOUSE_USER") or "default", password=os.environ["CLICKHOUSE_PASSWORD"],
                                       database=os.environ.get("CLICKHOUSE_DATABASE", "default"), secure=True)
    # ReplacingMergeTree dedupes re-runs on id.
    if obs_rows:
        ch.insert("lf_observations", obs_rows, column_names=["id", "trace_id", "parent_id", "name", "type", "start_time",
                  "end_time", "latency_ms", "model", "input_tokens", "output_tokens", "total_tokens", "level",
                  "status_message", "metadata"])
    if trace_rows:
        ch.insert("lf_traces", trace_rows, column_names=["id", "name", "timestamp", "tags", "latency", "total_cost",
                  "session_id", "metadata", "input", "output", "scores"])
    if score_rows:
        ch.insert("lf_scores", score_rows, column_names=["id", "trace_id", "observation_id", "name", "value",
                  "timestamp", "comment"])
    print(f"synced since {since}: {len(trace_rows)} traces, {len(obs_rows)} observations, {len(score_rows)} scores")


if __name__ == "__main__":
    main()
