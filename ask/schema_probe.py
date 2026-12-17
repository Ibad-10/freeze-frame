"""Print column names/types of the tables the ask agent may query, using the read-only user. No secrets printed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import config  # noqa: E402,F401
import clickhouse_connect  # noqa: E402

c = clickhouse_connect.get_client(host=config.env("CLICKHOUSE_HOST"), port=int(config.env("CLICKHOUSE_PORT") or 8443),
                                  username=config.env("CLICKHOUSE_READONLY_USER"),
                                  password=config.env("CLICKHOUSE_READONLY_PASSWORD"),
                                  database=config.env("CLICKHOUSE_DATABASE") or "default", secure=True)
for t in ("frames", "events", "load_5min", "moments", "freeze"):
    try:
        cols = c.query("SELECT name, type FROM system.columns WHERE database = currentDatabase() AND table = %(t)s",
                       parameters={"t": t}).result_rows
        n = c.command(f"SELECT count() FROM {t} WHERE match_id = '3943043'")
        print(t, n, ", ".join(f"{a} {b}" for a, b in cols))
    except Exception as e:  # noqa: BLE001
        print(t, "ERR", str(e)[:200])
print(c.query("SELECT type, count() FROM events WHERE match_id='3943043' GROUP BY type ORDER BY 2 DESC LIMIT 20").result_rows)
print(c.query("SELECT * FROM load_5min WHERE match_id='3943043' LIMIT 2").result_rows)
print(c.query("SELECT * FROM freeze WHERE match_id='3943043' LIMIT 2").result_rows)
