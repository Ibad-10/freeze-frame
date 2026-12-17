import os
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(API), str(API.parent)]

# Tests never touch the network services: degraded data mode, no tracing, template pundit.
for k in ("CLICKHOUSE_HOST", "CLICKHOUSE_PASSWORD", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "ANTHROPIC_API_KEY",
          "ELEVENLABS_API_KEY", "MISTRAL_API_KEY"):
    os.environ[k] = ""
os.environ.setdefault("SOURCE", "statsbomb")
os.environ["MODELS_URL"] = "http://127.0.0.1:9"
os.environ["PREWARM"] = "0"

import config  # noqa: E402,F401
