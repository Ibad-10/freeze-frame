"""Shared settings. Keys come from ../.env via python-dotenv; values are never logged."""
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

API_DIR = Path(__file__).resolve().parent
ROOT = API_DIR.parent
for p in (str(API_DIR), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

load_dotenv(ROOT / ".env")
for _k in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET"):  # blank values would shadow ~/.modal.toml
    if not (os.getenv(_k) or "").strip():
        os.environ.pop(_k, None)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

DATA_OUT = ROOT / "data" / "out"
VIDEO_OUT = ROOT / "video" / "out"
MOCK = ROOT / "contracts" / "mock"
CACHE = API_DIR / "cache"
CACHE.mkdir(exist_ok=True)

MATCH_ID = os.getenv("MATCH_ID", "")
SOURCE = os.getenv("SOURCE", "").lower()  # video | statsbomb | metrica | "" (auto)

PUNDIT_MODEL = os.getenv("PUNDIT_MODEL", "claude-sonnet-5-5")


def env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def ch_configured() -> bool:
    return bool(env("CLICKHOUSE_HOST") and env("CLICKHOUSE_PASSWORD"))


def langfuse_configured() -> bool:
    return bool(env("LANGFUSE_PUBLIC_KEY") and env("LANGFUSE_SECRET_KEY"))


def anthropic_configured() -> bool:
    return bool(env("ANTHROPIC_API_KEY"))
