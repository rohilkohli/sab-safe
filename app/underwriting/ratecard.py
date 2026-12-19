"""Filed rate card and the pricing guardrail.

The AI never sets a price. The insurer's filed rate card sets the base premium, and the
risk model may only request a loading or discount. That request is clamped to the band the
insurer has filed. Everything here is ILLUSTRATIVE: the rates and band are not a real filing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class FiledRateCard:
    insurer: str = "Illustrative Insurer (demo rates, not a real filing)"
    version: str = "RC-2026-12-demo"
    fire_per_mille: dict = field(default_factory=lambda: {
        "kirana": 0.95, "sweets": 2.10, "electronics": 1.15, "garments": 1.30, "pharmacy": 1.00})
    burglary_per_mille: dict = field(default_factory=lambda: {
        "kirana": 1.10, "sweets": 0.80, "electronics": 2.40, "garments": 1.60, "pharmacy": 1.20})
    device_per_mille: float = 5.0
    accident_per_head: float = 150.0
    liability_flat: dict = field(default_factory=lambda: {
        "kirana": 350.0, "sweets": 450.0, "electronics": 400.0, "garments": 380.0, "pharmacy": 420.0})
    loading_min: float = -0.15   # largest discount the filing allows
    loading_max: float = 0.25    # largest loading the filing allows
    gst: float = 0.18


DEFAULT_CARD = FiledRateCard()


def clamp_loading(card: FiledRateCard, requested: float) -> dict:
    """Clamp a requested loading into the filed band. Non-finite requests are priced at the filed ceiling and flagged."""
    if requested is None or not math.isfinite(requested):
        # Unknown or broken risk output is never a silent discount: price at the filed ceiling and flag it for referral.
        return {"requested": float(card.loading_max), "applied": float(card.loading_max), "clamped": True,
                "reason": "non_finite_request", "non_finite": True}
    applied = min(max(requested, card.loading_min), card.loading_max)
    clamped = applied != requested
    reason = None
    if clamped:
        reason = "above_filed_max" if requested > card.loading_max else "below_filed_min"
    return {"requested": float(requested), "applied": float(applied), "clamped": clamped, "reason": reason}


def price(card: FiledRateCard, *, trade: str, stock: float, fixtures: float, devices: float,
          staff: int, requested_loading: float, peak_topup_si: float = 0.0, include_fire: bool = True) -> dict:
    """Price a shop package from the filed card, with the loading guardrail applied.

    include_fire=False is for a merchant whose lender already insures the shop against fire: we then quote only the
    gaps (theft, devices, staff, liability) and never sell a second fire policy."""
    fire_si = stock + fixtures
    lines = [
        {"key": "fire", "sum_insured": round(fire_si),
         "premium": fire_si * card.fire_per_mille[trade] / 1000.0},
        {"key": "burglary", "sum_insured": round(stock),
         "premium": stock * card.burglary_per_mille[trade] / 1000.0},
        {"key": "devices", "sum_insured": round(devices),
         "premium": devices * card.device_per_mille / 1000.0},
        {"key": "accident", "sum_insured": None, "premium": staff * card.accident_per_head},
        {"key": "liability", "sum_insured": 500_000, "premium": card.liability_flat[trade]},
    ]
    if not include_fire:
        lines = [l for l in lines if l["key"] != "fire"]
    subtotal = sum(l["premium"] for l in lines)
    guard = clamp_loading(card, requested_loading)
    loading_amount = subtotal * guard["applied"]
    net = subtotal + loading_amount
    gst = net * card.gst

    # Optional peak-season top-up: fire + burglary rate on the extra stock for 60 days.
    topup = None
    if peak_topup_si > 0:
        rate = ((card.fire_per_mille[trade] if include_fire else 0.0) + card.burglary_per_mille[trade]) / 1000.0
        base = peak_topup_si * rate * (60 / 365)
        topup_net = base * (1 + guard["applied"])
        topup = {"extra_sum_insured": round(peak_topup_si), "days": 60,
                 "premium": round(topup_net * (1 + card.gst))}

    return {
        "rate_card": {"insurer": card.insurer, "version": card.version},
        "lines": [{**l, "premium": round(l["premium"])} for l in lines],
        "subtotal": round(subtotal),
        "guardrail": {**guard, "band_min": card.loading_min, "band_max": card.loading_max,
                      "premium_at_band_min": round(subtotal * (1 + card.loading_min)),
                      "premium_at_band_max": round(subtotal * (1 + card.loading_max))},
        "loading_amount": round(loading_amount),
        "net_premium": round(net),
        "gst": round(gst),
        "total": round(net + gst),
        "peak_topup": topup,
    }
