"""Runtime configuration. Everything is read from environment variables.

The Anthropic base URL has its own variable (DS_ANTHROPIC_URL) on purpose, so the app
never picks up an unrelated ANTHROPIC_BASE_URL that another tool may have set.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DS_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "sabsafe.db"
WEB_DIR = BASE_DIR / "web"
SAMPLES_DIR = WEB_DIR / "samples"

# auto: use Claude when ANTHROPIC_API_KEY is set, otherwise the offline fallback.
# anthropic: require the key. offline: never call a model (development / CI only).
AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
ANTHROPIC_URL = os.getenv("DS_ANTHROPIC_URL", "https://api.anthropic.com")
AI_TIMEOUT_S = float(os.getenv("DS_AI_TIMEOUT_S", "40"))

# Claims at or below this amount (INR) with clean evidence are recommended for fast-track.
FAST_TRACK_LIMIT_INR = int(os.getenv("DS_FAST_TRACK_LIMIT_INR", "25000"))

# Pilot decision rule (from the pitch): >= 3% offer-to-paid proves the idea, < 1% kills it.
PILOT_PROVE_AT = 0.03
PILOT_KILL_BELOW = 0.01
PILOT_MIN_OFFERS = 1000
