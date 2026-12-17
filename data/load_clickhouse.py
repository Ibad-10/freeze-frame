"""Load data/out/ch/*.parquet into ClickHouse and (optionally) run the URL loader and metrics views.

Connection comes from environment variables (never hard-coded):
  CLICKHOUSE_HOST, CLICKHOUSE_USER (default 'default'), CLICKHOUSE_PASSWORD, CLICKHOUSE_PORT (default 8443),
  CLICKHOUSE_SECURE (default '1'), CLICKHOUSE_DATABASE (default 'default').

Usage:
  python load_clickhouse.py                 # ddl.sql + all local parquet + metrics.sql
  python load_clickhouse.py --url           # Metrica frames/events from GitHub via load_from_url.sql instead of
                                            #   the local parquet (load_5min still comes from the 25 fps parquet)
  python load_clickhouse.py --only load_5min__metrica   # insert just these out/ch files (comma-separated stems)
  python load_clickhouse.py --metrics-only  # only create the metrics.sql views (use when the api already loaded data)
  python load_clickhouse.py --dry-run       # print the statements and files, connect to nothing
Safe to re-run: each match partition is dropped before it is inserted.
"""
import os
import sys
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).parent
CH = HERE / "out" / "ch"


def statements(path: Path):
    """Split a .sql file on ';'. The SQL files keep ';' out of comments, so this is safe."""
    for s in path.read_text("utf-8").split(";"):
        code = [ln for ln in s.splitlines() if ln.strip() and not ln.strip().startswith("--")]
        if code:
            yield s.strip()


def main():
    dry = "--dry-run" in sys.argv
    client = None
    if not dry:
        import clickhouse_connect
        client = clickhouse_connect.get_client(
            host=os.environ["CLICKHOUSE_HOST"], username=os.environ.get("CLICKHOUSE_USER", "default"),
            password=os.environ.get("CLICKHOUSE_PASSWORD", ""), port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
            secure=os.environ.get("CLICKHOUSE_SECURE", "1") == "1",
            database=os.environ.get("CLICKHOUSE_DATABASE", "default"))

    def run(sql: str):
        print("SQL:", " ".join(sql.split())[:110])
        if client:
            client.command(sql)

    if "--metrics-only" in sys.argv:  # only (re)create the metrics.sql views, touch no data
        for s in statements(HERE / "metrics.sql"):
            run(s)
        return

    for s in statements(HERE / "ddl.sql"):
        run(s)

    url_mode = "--url" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    for f in sorted(CH.glob("*.parquet")):
        table, source = f.stem.split("__")
        if only is not None and f.stem not in only:
            continue
        if url_mode and source == "metrica" and table in ("frames", "events"):
            continue  # load_from_url.sql fills Metrica frames/events from the web (load_5min stays the 25 fps parquet)
        tbl = pq.read_table(f)
        for mid in sorted(set(tbl.column("match_id").to_pylist())):
            run(f"ALTER TABLE {table} DROP PARTITION '{mid}'")
        print(f"INSERT {table} <- {f.name} ({tbl.num_rows:,} rows)")
        if client:
            client.raw_insert(table, column_names=tbl.column_names, insert_block=f.read_bytes(), fmt="Parquet")

    if url_mode:
        for s in statements(HERE / "load_from_url.sql"):
            run(s)
    if only is None:
        for s in statements(HERE / "metrics.sql"):
            run(s)

    if client:
        for table in ("frames", "events", "freeze", "load_5min"):
            rows = client.query(f"SELECT match_id, count() FROM {table} GROUP BY match_id ORDER BY match_id").result_rows
            print(table, rows)


if __name__ == "__main__":
    main()
