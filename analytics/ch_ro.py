"""Read-only ClickHouse client from the orchestrator's env vars (never printed)."""
import os

import clickhouse_connect


def client():
    return clickhouse_connect.get_client(
        host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
        username=os.environ["CLICKHOUSE_READONLY_USER"], password=os.environ["CLICKHOUSE_READONLY_PASSWORD"],
        secure=os.environ.get("CLICKHOUSE_SECURE", "1") == "1", database=os.environ.get("CLICKHOUSE_DATABASE", "default"))


if __name__ == "__main__":
    c = client()
    print(c.query("SELECT match_id, count(), uniq(id), min(minute_start), max(minute_start) FROM load_5min GROUP BY match_id").result_rows)
    for r in c.query("SELECT id, team, count() n, round(sum(distance_m)) d, round(sum(hsr_m)) h, sum(sprints) s, "
                     "round(sum(minutes_on), 1) m FROM load_5min WHERE match_id = 'metrica_game1' "
                     "GROUP BY id, team ORDER BY team, d DESC").result_rows:
        print(r)
