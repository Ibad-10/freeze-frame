"""Freeze Frame API (FastAPI in ../api) hosted on Modal.

Deploy (from the repo root):
    .venv/Scripts/modal deploy deploy/modal_api.py

Keep one container warm for the judging window (17:30-18:20 London), then drop back to zero:
    .venv/Scripts/python deploy/warm.py 1     # at 17:30
    .venv/Scripts/python deploy/warm.py 0     # at 18:20
(Alternative: MIN_CONTAINERS=1 .venv/Scripts/modal deploy deploy/modal_api.py, then redeploy without it.)

After a redeploy, an idle container from the previous version can keep answering for a few minutes. Check with
`.venv/Scripts/modal container list` and stop the old one: `.venv/Scripts/modal container stop -y <id>`.

Stop:
    .venv/Scripts/modal app stop freeze-frame-api
"""
import os
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "freeze-frame-api"
MIN_CONTAINERS = int(os.getenv("MIN_CONTAINERS", "0"))

# Pinned to the versions in the repo's working .venv (Python 3.12).
PIP = [
    "fastapi==0.168.1",
    "starlette==1.10.0",
    "uvicorn==0.58.0",
    "sse-starlette==4.0.1",
    "pydantic==2.14.4",
    "numpy==2.5.5",
    "pandas==3.1.2",
    "pyarrow==26.0.1",
    "clickhouse-connect==1.14.0",
    "httpx==0.29.0",
    "python-dotenv==1.2.4",
    "mistralai==3.12.0",
    "anthropic==2.22.0",
    "langfuse==5.3.0",
    "opentelemetry-instrumentation-anthropic==0.64.1",
]

SKIP = ("__pycache__", "*.pyc", ".pytest_cache", "*.log", ".devin", "INBOX.md", "BRIEF.md", "PROGRESS.md", ".env*")
STAGE = Path(__file__).resolve().parent / ".stage"

# Other agents keep writing into these folders (the local API fills api/cache), and Modal aborts an upload whose
# files change mid-build. So at deploy time we snapshot them into deploy/.stage and upload the snapshot.
DIRS = {  # source -> (remote path, extra ignore patterns)
    "api": ("/root/api", ("tests", "scripts")),
    "agent": ("/root/agent", ()),
    "contracts": ("/root/contracts", ()),
    "scripts": ("/root/scripts", ()),
    "data/out": ("/root/data/out", ("*.csv", "ch", "raw")),  # StatsBomb + Metrica parquet feeds
    "video/out": ("/root/video/out", ("*.png", "*.npz")),  # tracked clip rows, video.json, overlay mp4
}
if modal.is_local():
    import shutil

    shutil.rmtree(STAGE, ignore_errors=True)
    for src, (_, extra) in DIRS.items():
        shutil.copytree(ROOT / src, STAGE / src, ignore=shutil.ignore_patterns(*SKIP, *extra))
    for f in ("ddl.sql", "load_from_url.sql"):
        shutil.copy2(ROOT / "data" / f, STAGE / "data" / f)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(*PIP)
    .env({"PYTHONPATH": "/root/api:/root", "PREWARM": "1", "WARM_MODELS": "1"})
    # api is copied into the image so api/cache (moment JSON, TTS mp3, draw_log) stays writable.
    .add_local_dir(STAGE / "api", "/root/api", copy=True)
)
for src, (remote, _) in DIRS.items():
    if src != "api":
        image = image.add_local_dir(STAGE / src, remote)
for f in ("ddl.sql", "load_from_url.sql"):
    image = image.add_local_file(STAGE / "data" / f, f"/root/data/{f}")

app = modal.App(APP_NAME, image=image)


@app.function(
    secrets=[modal.Secret.from_name("freeze-frame-api-env"), modal.Secret.from_name("moment-pundit-api")],
    cpu=2,
    memory=4096,
    timeout=1800,  # SSE replay streams are long-lived; the browser's EventSource reconnects after this
    min_containers=MIN_CONTAINERS,
    max_containers=4,
    scaledown_window=300,
)
@modal.concurrent(max_inputs=50)
@modal.asgi_app()
def web():
    # CORS: api/main.py already allows every origin ("*"), which covers *.vercel.app and localhost.
    import main  # api/main.py (on PYTHONPATH as /root/api); equivalent to api.main:app

    return main.app
