"""Central configuration for EcoPulse (UX/DX/AX single source of truth)."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT_DIR / ".env")

APP_NAME: str = os.getenv("APP_NAME", "EcoPulse")
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_USERNAME: str = os.getenv("TELEGRAM_BOT_USERNAME", "rdm_ecopulse_bot")
TELEGRAM_POLLING_ENABLED: bool = os.getenv("TELEGRAM_POLLING_ENABLED", "true").lower() == "true"
VERIFICATION_MODE: str = os.getenv("VERIFICATION_MODE", "zero_api_key")
PORT: int = int(os.getenv("PORT", "8000"))
MAX_RECEIPT_BYTES: int = 10 * 1024 * 1024  # 10 MB upload limit
ALLOWED_ORIGINS: list[str] = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,http://localhost:5173",
    ).split(",")
    if o.strip()
]

DATA_PROC_DIR = ROOT_DIR / "data" / "processed"
ARTIFACTS_DIR = ROOT_DIR / "ml" / "artifacts"
RUNTIME_DIR = ROOT_DIR / "backend" / "data"
UPLOADS_DIR = RUNTIME_DIR / "uploads"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"

RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = RUNTIME_DIR / "runtime.db"
