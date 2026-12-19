"""Provider contract and the validator that sits between any AI output and the rest of the system.

Principle: the model PROPOSES structured fields; code VALIDATES and DISPOSES. Whatever a model
(or a merchant trying a prompt injection) returns, only whitelisted, range-checked fields for the
current step can ever reach underwriting, and no model output can touch price or claim outcome.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Protocol

# Fields each conversation step may set, and which must be present before the step can advance.
STEP_FIELDS = {
    "stock": ["stock_confirmed", "stock_value_inr"],
    "hazards": ["lpg_or_fryer", "extinguisher", "wiring_concern"],
    "premises": ["staff", "night_cover"],
    "cover": ["existing_fire_cover", "existing_cover_unsure"],
}
STEP_REQUIRED = {
    "stock": ["stock_confirmed"],
    "hazards": ["lpg_or_fryer", "extinguisher", "wiring_concern"],   # unanswered is never treated as "wiring is fine"
    "premises": ["staff", "night_cover"],
    "cover": ["existing_fire_cover"],
}
BOOL_FIELDS = {"stock_confirmed", "lpg_or_fryer", "extinguisher", "wiring_concern", "night_cover",
               "existing_fire_cover", "existing_cover_unsure"}
PHOTO_KEYS = ("is_shop_interior", "image_quality_ok", "extinguisher_visible", "lpg_cylinder_visible", "wiring_concern",
              "night_protection_visible", "clutter", "notes")


def _only(raw: dict, keys) -> dict:
    return {k: raw.get(k) for k in keys if k in raw}


STOCK_MIN, STOCK_MAX = 10_000, 50_000_000     # INR; outside this the value is rejected
STAFF_MAX = 50


class ProviderError(RuntimeError):
    """The model call failed or returned something unusable."""


@dataclass
class Extraction:
    fields: dict
    ack: str | None
    source: str                   # "claude" | "gemini" | "offline_rules"
    model: str
    latency_ms: int = 0
    rejected: list = field(default_factory=list)
    note: str | None = None       # e.g. "gemini_error: http 429, used offline rules"
    proposed: dict = field(default_factory=dict)   # what the reader returned BEFORE validation (for the AI-checks tab; never used for pricing)
    pii_redacted: dict = field(default_factory=dict)  # counts of identifiers masked before calling a remote LLM


class Provider(Protocol):
    mode: str                     # "claude" | "gemini" | "offline"
    model: str

    def extract(self, step: str, text: str, language: str, context: dict) -> Extraction: ...
    def observe_photo(self, image: bytes, media_type: str, context: dict) -> dict: ...
    def assess_claim(self, baseline: bytes | None, claim: bytes, media_type: str, loss_type: str,
                     description: str, context: dict) -> dict | None: ...
    def status(self) -> dict: ...


def _as_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in {"true", "false"}:
        return v.strip().lower() == "true"
    return None


def _as_number(v) -> float | None:
    """A finite real number, or None. Booleans, NaN and infinity are not numbers here."""
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


_ACK_BAD = re.compile(r"[\d₹]|https?:|approv|premium|claim|प्रीमियम|क्लेम|रुपय|लाख", re.I)


def safe_ack(ack) -> str | None:
    """The model's one-line acknowledgement is shown to the merchant, so it may not carry numbers, money or decisions."""
    if not isinstance(ack, str):
        return None
    ack = ack.strip()[:160]
    return ack if ack and not _ACK_BAD.search(ack) else None


def validate_fields(step: str, raw: dict) -> tuple[dict, list]:
    """Keep only whitelisted, well-typed, in-range fields for this step. Report what was dropped."""
    allowed = set(STEP_FIELDS.get(step, []))
    clean: dict = {}
    rejected: list = []
    for k, v in (raw or {}).items():
        if v is None:
            continue
        if k not in allowed:
            rejected.append({"field": k, "reason": "not_allowed_in_step"})
            continue
        if k in BOOL_FIELDS:
            b = _as_bool(v)
            if b is None:
                rejected.append({"field": k, "reason": "not_boolean"})
            else:
                clean[k] = b
        elif k == "stock_value_inr":
            n = _as_number(v)
            if n is None:
                rejected.append({"field": k, "reason": "not_number"})
                continue
            if not (STOCK_MIN <= n <= STOCK_MAX):
                rejected.append({"field": k, "reason": "out_of_range"})
            else:
                clean[k] = int(round(n))
        elif k == "staff":
            f = _as_number(v)
            if f is None or f != int(f):
                rejected.append({"field": k, "reason": "not_number"})
                continue
            n = int(f)
            if not (0 <= n <= STAFF_MAX):
                rejected.append({"field": k, "reason": "out_of_range"})
            else:
                clean[k] = n
    return clean, rejected


def missing_required(step: str, answers: dict) -> list[str]:
    """Required fields still unanswered for the step (stock needs a value once the estimate is rejected)."""
    miss = [f for f in STEP_REQUIRED[step] if f not in answers]
    if step == "stock" and answers.get("stock_confirmed") is False and "stock_value_inr" not in answers:
        miss.append("stock_value_inr")
    return miss
