"""Runtime configuration. Everything is read from environment variables.

The Anthropic base URL has its own variable (DS_ANTHROPIC_URL) on purpose, so the app
never picks up an unrelated ANTHROPIC_BASE_URL that another tool may have set.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Load simple KEY=VALUE entries from .env without printing values. Skipped under pytest."""
    if "pytest" in sys.modules or not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        if k:
            os.environ.setdefault(k, v)


_load_dotenv(BASE_DIR / ".env")
DATA_DIR = Path(os.getenv("DS_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "sabsafe.db"
WEB_DIR = BASE_DIR / "web"
SAMPLES_DIR = WEB_DIR / "samples"

# auto: Claude when ANTHROPIC_API_KEY is set, else Gemini when GEMINI_API_KEY is set, else the offline fallback.
# anthropic / gemini: require that provider's key. offline: never call a model (development / CI only).
AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
ANTHROPIC_URL = os.getenv("DS_ANTHROPIC_URL", "https://api.anthropic.com")
# Free key: https://aistudio.google.com/apikey
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
GEMINI_DECISION_MODEL = os.getenv("GEMINI_DECISION_MODEL", "gemini-decision-2")
GEMINI_TRANSCRIBE_MODEL = os.getenv("GEMINI_TRANSCRIBE_MODEL", "gemini-transcribe-1")
GEMINI_TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
GEMINI_DECISION_CONFIDENCE_MIN = float(os.getenv("DS_DECISION_CONFIDENCE_MIN", "0.65"))
GEMINI_URL = os.getenv("DS_GEMINI_URL", "https://generativelanguage.googleapis.com")
AI_TIMEOUT_S = float(os.getenv("DS_AI_TIMEOUT_S", "40"))

# Claims at or below this amount (INR) with clean evidence are recommended for fast-track.
FAST_TRACK_LIMIT_INR = int(os.getenv("DS_FAST_TRACK_LIMIT_INR", "25000"))

# Above this amount (INR) a licensed surveyor is mandatory for a non-motor general-insurance claim
# (Insurance Act s.64UM; IRDAI order under s.64UM(10): motor INR 50,000, other lines INR 1 lakh, as stated in
# insurers' own surveyor policies, e.g. Universal Sompo, Feb 2025). The AI prepares the file; it cannot replace the
# surveyor above this line. Confirm the exact figure for fire with the partner insurer (one trade report cites
# INR 50,000 for fire and engineering), which is why it is configurable.
SURVEYOR_MANDATORY_ABOVE_INR = int(os.getenv("DS_SURVEYOR_MANDATORY_ABOVE_INR", "100000"))

# Pilot decision rule (from the pitch): >= 3% offer-to-paid proves the idea, < 1% kills it.
PILOT_PROVE_AT = 0.03
PILOT_KILL_BELOW = 0.01
PILOT_MIN_OFFERS = 1000

# Security & governance hardening (all optional for local demo; set in production).
AUDIT_SIGNING_KEY = os.getenv("DS_AUDIT_SIGNING_KEY", "").strip()
REVIEWER_TOKEN = os.getenv("DS_REVIEWER_TOKEN", "").strip()
API_RATE_LIMIT_PER_MIN = int(os.getenv("DS_API_RATE_LIMIT_PER_MIN", "120"))
