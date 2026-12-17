"""Dev server for the ask feature only: the shared API app plus the ask router, on a side port.
Run from ask/:  PREWARM=0 WARM_MODELS=0 ../.venv/Scripts/python dev_server.py 8011
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
import config  # noqa: E402,F401
import uvicorn  # noqa: E402

import ask_player  # noqa: E402
import main  # noqa: E402

if not any(getattr(r, "path", "") == "/api/player/{pid}/ask" for r in main.app.routes):
    main.app.include_router(ask_player.router)

if __name__ == "__main__":
    uvicorn.run(main.app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8011)
