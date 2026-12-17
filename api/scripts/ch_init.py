"""Create ClickHouse tables and load all frame sources + parquet files. Run from api/: python scripts/ch_init.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402,F401
import ch  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(ch.init(load="--ddl-only" not in sys.argv), indent=1, default=str))
