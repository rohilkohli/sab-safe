"""Offline provider: rule-based parsing + classical image stats. Not AI, and labelled as such."""
from __future__ import annotations

import time

from ..claims import imaging
from . import rules
from .base import Extraction, validate_fields


class OfflineProvider:
    mode = "offline"
    model = "offline-rules-v1"

    def extract(self, step: str, text: str, language: str, context: dict) -> Extraction:
        t0 = time.time()
        raw = rules.extract(step, text)
        fields, rejected = validate_fields(step, raw)
        lang = "hi" if rules.has_devanagari(text) else language
        ack = rules.ACK.get(lang, rules.ACK["en"])[0] if fields else None
        return Extraction(fields=fields, ack=ack, source="offline_rules", model=self.model,
                          latency_ms=int((time.time() - t0) * 1000), rejected=rejected, proposed=dict(raw))

    def observe_photo(self, image: bytes, media_type: str, context: dict) -> dict:
        img = imaging.load(image)
        q = imaging.quality(img)
        return {
            "source": "offline_stats", "model": self.model,
            "is_shop_interior": None, "extinguisher_visible": None, "lpg_cylinder_visible": None,
            "wiring_concern": None, "night_protection_visible": None,
            "clutter": round(imaging.clutter_proxy(img), 2), "image_quality_ok": q["ok"], "quality": q,
            "notes": "Offline mode: only image quality and a clutter proxy were measured. Objects are not detected without the vision model.",
        }

    def assess_claim(self, baseline, claim, media_type, loss_type, description, context):
        return None

    def status(self) -> dict:
        return {"mode": "offline", "model": self.model, "ai_core": False,
                "label": "OFFLINE RULES - not AI", "detail": "No ANTHROPIC_API_KEY or GEMINI_API_KEY set. Language understanding and photo reading use simple rules."}
