"""Agent report card: SQL over the Langfuse copies in ClickHouse (lf_traces, lf_observations, lf_scores) plus draw_log.

The sync (../scripts/langfuse_to_clickhouse.py, owned by the orchestrator) runs every 60 s in the background.
"""
import logging
import subprocess
import sys
import threading
import time

import ch
import config

log = logging.getLogger("report")

QUERIES = {
    "verifier": """
SELECT count() AS beats, round(avg(value), 3) AS pass_rate, countIf(value = 0) AS failed
FROM lf_scores FINAL WHERE name = 'verified'""",
    "draw_log": """
SELECT model, count() AS drawings, round(avg(verified), 3) AS verified_rate, sum(corrected) AS corrected,
       countIf(computed IS NOT NULL) AS numeric_claims
FROM draw_log GROUP BY model ORDER BY drawings DESC""",
    "latency": """
SELECT name, any(type) AS type, count() AS n,
       round(quantile(0.5)(latency_ms)) AS p50_ms, round(quantile(0.95)(latency_ms)) AS p95_ms,
       round(max(latency_ms)) AS max_ms
FROM lf_observations FINAL GROUP BY name ORDER BY n DESC""",
    "tokens": """
SELECT if(model = '', 'unknown', model) AS model, count() AS calls, sum(input_tokens) AS input_tokens,
       sum(output_tokens) AS output_tokens, sum(total_tokens) AS total_tokens,
       round(quantile(0.5)(latency_ms)) AS p50_ms
FROM lf_observations FINAL WHERE lower(type) = 'generation' GROUP BY model ORDER BY calls DESC""",
    "gpu": """
SELECT name, count() AS calls,
       max(toInt32OrZero(trim(BOTH '"' FROM JSONExtractRaw(metadata, 'containers')))) AS max_containers,
       round(avg(toInt32OrZero(trim(BOTH '"' FROM JSONExtractRaw(metadata, 'containers')))), 1) AS avg_containers,
       sum(toInt32OrZero(trim(BOTH '"' FROM JSONExtractRaw(metadata, 'n_rollouts')))) AS rollouts,
       round(quantile(0.5)(latency_ms)) AS p50_ms
FROM lf_observations FINAL WHERE name IN ('model.whatif', 'model.pitch_control', 'model.warm', 'model.forecast')
GROUP BY name""",
    "sandbox": """
SELECT count() AS runs, countIf(trim(BOTH '"' FROM JSONExtractRaw(metadata, 'exit_code')) = '0') AS ok,
       round(quantile(0.5)(latency_ms)) AS p50_ms, round(quantile(0.95)(latency_ms)) AS p95_ms
FROM lf_observations FINAL WHERE name = 'sandbox.run'""",
    "traces": """
SELECT name, count() AS traces, round(quantile(0.5)(latency) , 2) AS p50_s, round(quantile(0.95)(latency), 2) AS p95_s,
       round(sum(total_cost), 4) AS cost_usd
FROM lf_traces FINAL GROUP BY name ORDER BY traces DESC""",
}

_sync = {"last": None, "ok": None, "error": None, "running": False}


def sync_once():
    script = config.ROOT / "scripts" / "langfuse_to_clickhouse.py"
    if not script.exists() or not config.langfuse_configured() or not ch.enabled():
        return
    _sync["running"] = True
    try:
        r = subprocess.run([sys.executable, str(script)], cwd=str(config.ROOT), capture_output=True, text=True, timeout=120)
        _sync.update(last=time.time(), ok=r.returncode == 0, error=None if r.returncode == 0 else r.stderr[-300:])
    except Exception as e:  # noqa: BLE001
        _sync.update(last=time.time(), ok=False, error=str(e)[:300])
    finally:
        _sync["running"] = False


def start_sync_loop(every_s: int = 60):
    def loop():
        while True:
            sync_once()
            time.sleep(every_s)

    threading.Thread(target=loop, daemon=True, name="lf-sync").start()


def report() -> dict:
    out = {"engine": ch.mode(), "sync": {k: _sync[k] for k in ("last", "ok", "error")}, "sections": {}}
    if not ch.enabled():
        out["error"] = "ClickHouse not configured"
        return out
    for key, sql in QUERIES.items():
        try:
            df = ch.q(sql.strip(), tag=f"report.{key}")
            out["sections"][key] = {"sql": sql.strip(), "rows": df.astype(object).where(df.notna(), None).to_dict(orient="records"),
                                    "ms": ch.QUERY_LOG[-1]["ms"]}
        except Exception as e:  # noqa: BLE001
            out["sections"][key] = {"sql": sql.strip(), "rows": [], "error": str(e)[:200]}
    v = out["sections"].get("verifier", {}).get("rows") or [{}]
    out["summary"] = {"verifier_pass_rate": v[0].get("pass_rate"), "beats_scored": v[0].get("beats")}
    return out
