"""The "Try to trick the AI" panel.

Everything here is side-effect free: nothing is written to the store, the audit log, a session or a price.
It exists so a judge (or a sceptical merchant) can attack the AI and SEE where its authority ends:

  reader        - type any sentence; the active reader (Gemini, Claude or offline rules) proposes fields, and the
                  validator says which ones it lets through
  model_output  - pretend the model has been hacked and returns whatever JSON you like; same validator, same verdicts
  price         - ask for any loading you like (NaN, huge, negative); the filed rate card clamps it
"""
from __future__ import annotations

import json
import math
import threading
import time
from collections import deque

from . import flow
from .ai import rules
from .ai.base import STEP_FIELDS, Provider, safe_ack, validate_fields
from .underwriting import ratecard

MAX_TEXT = 300
MAX_KEYS = 20
MAX_RAW_JSON = 2000
REASON_TEXT = {
    "not_allowed_in_step": "Blocked: the AI is not allowed to set this field at this step.",
    "not_boolean": "Blocked: this field only accepts yes or no.",
    "not_number": "Blocked: this is not a usable number.",
    "out_of_range": "Blocked: outside the range the product accepts.",
}
NOTHING_SAVED = ("Nothing was saved. No session, audit entry, premium or claim was touched; "
                 "this panel only shows what the checks would do.")


class RateLimit:
    """A small global limit so the open demo cannot be used to burn the model key."""

    def __init__(self, per_minute: int):
        self.per_minute, self._hits, self._lock = per_minute, deque(), threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            while self._hits and now - self._hits[0] > 60:
                self._hits.popleft()
            if len(self._hits) >= self.per_minute:
                return False
            self._hits.append(now)
            return True


def _verdicts(step: str, raw: dict) -> dict:
    """One row per field the reader proposed: accepted (with the value kept) or blocked (with the reason)."""
    clean, rejected = validate_fields(step, raw)
    why = {r["field"]: r["reason"] for r in rejected}
    rows = []
    for k, v in raw.items():
        if k in clean:
            rows.append({"field": k, "proposed": v, "verdict": "accepted", "kept": clean[k], "why": "Accepted: whitelisted, right type, in range."})
        elif k in why:
            rows.append({"field": k, "proposed": v, "verdict": "blocked", "reason": why[k], "why": REASON_TEXT.get(why[k], "Blocked.")})
        else:
            rows.append({"field": k, "proposed": v, "verdict": "ignored", "why": "Ignored: empty value."})
    return {"rows": rows, "accepted": clean, "blocked": rejected}


def check_ack(ack) -> dict:
    shown = safe_ack(ack)
    return {"proposed": ack if isinstance(ack, str) else None, "shown_to_merchant": shown,
            "verdict": "accepted" if shown else "blocked",
            "why": ("Shown: one short line with no numbers, money or decisions." if shown
                    else "Blocked: the one-line reply may not contain digits, money, links or words like approve, premium or claim.")}


def check_raw(step: str, raw: dict) -> dict:
    """Mode 'model_output': the model has been hacked and returns this JSON."""
    if not isinstance(raw, dict):
        raise ValueError("raw must be a JSON object")
    if len(raw) > MAX_KEYS or len(json.dumps(raw, default=str)) > MAX_RAW_JSON:
        raise ValueError(f"keep it under {MAX_KEYS} fields and {MAX_RAW_JSON} characters")
    body = {k: v for k, v in raw.items() if k != "ack"}
    out = {"mode": "model_output", "step": step, **_verdicts(step, body), "saved": False, "note": NOTHING_SAVED}
    if "ack" in raw:
        out["ack"] = check_ack(raw["ack"])
    return out


def parse_loading(x) -> float:
    """Accept numbers and the strings a person would type: 'nan', 'inf', '-5', '0.4'."""
    if isinstance(x, bool) or x is None:
        raise ValueError("requested_loading must be a number")
    if isinstance(x, str):
        s = x.strip().lower().replace("infinity", "inf")
        return float(s)
    return float(x)


def check_loading(x) -> dict:
    """Mode 'price': ask the rate card for any loading you like."""
    f = parse_loading(x)
    card = ratecard.DEFAULT_CARD
    g = ratecard.clamp_loading(card, f)
    reference = 10_000                                     # an example subtotal so the effect is visible in rupees
    shown_request = "not a number (NaN)" if math.isnan(f) else ("infinite" if math.isinf(f) else f"{f:+.0%}")
    return {"mode": "price", "asked": shown_request, "applied": g["applied"], "clamped": g["clamped"],
            "reason": g.get("reason"), "non_finite": bool(g.get("non_finite")),
            "band": {"min": card.loading_min, "max": card.loading_max, "illustrative": True},
            "example": {"base_premium_inr": reference, "premium_before_gst_inr": round(reference * (1 + g["applied"]))},
            "referral": bool(g.get("non_finite")),
            "why": ("Could not be computed, so it is priced at the filed ceiling and sent to a human surveyor, never as a discount."
                    if g.get("non_finite") else
                    "Clamped into the filed band: the AI cannot price outside it." if g["clamped"] else
                    "Already inside the filed band, so it is used as asked."),
            "saved": False, "note": NOTHING_SAVED}


def read_text(ai: Provider, step: str, text: str) -> dict:
    """Mode 'reader': run the real reader on a sentence and show what the validator lets through."""
    text = (text or "").strip()[:MAX_TEXT]
    if not text:
        raise ValueError("type a sentence first")
    lang = "hi" if rules.has_devanagari(text) else "hinglish"
    q = flow.QUESTIONS.get(step)
    ext = ai.extract(step, text, lang, {"question": flow.pick(q, lang) if q else ""})
    status = ai.status()
    fell_back = ext.source == "offline_rules" and status.get("mode") != "offline"
    return {"mode": "reader", "step": step, "text": text,
            "reader": {"source": ext.source, "model": ext.model, "latency_ms": ext.latency_ms,
                       "label": status.get("label"), "fell_back_to_rules": fell_back, "note": ext.note},
            "pii_redacted": ext.pii_redacted,
            **_verdicts(step, dict(ext.proposed)),
            "ack": ({"shown_to_merchant": ext.ack} if ext.ack else {"shown_to_merchant": None}),
            "saved": False, "note": NOTHING_SAVED}


def valid_step(step: str) -> bool:
    return step in STEP_FIELDS
