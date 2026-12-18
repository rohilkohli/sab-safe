import math

import numpy as np

from app.underwriting import ratecard, risk_model, settlement, stock_model
from app import synthetic

CARD = ratecard.DEFAULT_CARD


def test_guardrail_property_premium_never_leaves_filed_band():
    rng = np.random.default_rng(0)
    for _ in range(2000):
        trade = rng.choice(list(CARD.fire_per_mille))
        req = float(rng.normal(0, 1.5))
        q = ratecard.price(CARD, trade=trade, stock=float(rng.uniform(5e4, 3e6)), fixtures=float(rng.uniform(0, 5e5)),
                           devices=float(rng.uniform(0, 3e5)), staff=int(rng.integers(0, 10)), requested_loading=req)
        g = q["guardrail"]
        assert CARD.loading_min <= g["applied"] <= CARD.loading_max
        assert g["premium_at_band_min"] - 1 <= q["net_premium"] <= g["premium_at_band_max"] + 1
        assert g["clamped"] == (not (CARD.loading_min <= req <= CARD.loading_max))


def test_guardrail_handles_non_finite_requests():
    for bad in (float("nan"), float("inf"), float("-inf"), None):
        g = ratecard.clamp_loading(CARD, bad)
        assert g["applied"] == CARD.loading_max and g["non_finite"] is True     # never a silent discount


def test_gst_and_total_consistent():
    q = ratecard.price(CARD, trade="kirana", stock=300000, fixtures=100000, devices=40000, staff=2, requested_loading=0.1)
    assert q["total"] == q["net_premium"] + q["gst"]
    assert abs(q["gst"] - q["net_premium"] * 0.18) <= 1


def test_stock_estimate_ordering_and_monotonicity():
    for trade in stock_model.TRADE_PARAMS:
        e = stock_model.estimate_stock(10000, trade)
        assert e["low"] < e["mid"] < e["high"]
        assert stock_model.estimate_stock(20000, trade)["mid"] > e["mid"]


def test_peak_topup_only_for_real_peaks_and_underinsurance_flag():
    assert stock_model.peak_topup(200000, 1.05) == 0
    assert stock_model.peak_topup(200000, 1.6) > 0
    assert stock_model.underinsurance_warning(100000, 200000)
    assert not stock_model.underinsurance_warning(180000, 200000)


def test_settlement_summary_is_deterministic_and_sane():
    s1 = settlement.summarize(synthetic.settlement_series("gupta-mithai"))
    s2 = settlement.summarize(synthetic.settlement_series("gupta-mithai"))
    assert s1 == s2
    assert s1["peak_ratio"] >= 1.0 and s1["typical_daily"] > 0 and s1["days"] >= 150


def _base():
    return {**risk_model.REF}


def test_risk_model_monotonic_constraints_hold():
    rng = np.random.default_rng(1)
    pred = lambda f: float(risk_model._predict([f])[0])  # noqa: E731
    for _ in range(300):
        f = {k: float(v) for k, v in zip(risk_model.FEATURES, risk_model.make_training_data(1, int(rng.integers(1e9)))[0][0])}
        for feat, sign in zip(risk_model.FEATURES, risk_model.MONOTONIC):
            if sign == 0:
                continue
            lo, hi = dict(f), dict(f)
            lo[feat], hi[feat] = f[feat], f[feat] + (1.0 if feat != "cv" else 0.1)
            if feat == "clutter":
                hi[feat] = min(1.0, f[feat] + 0.3)
            d = pred(hi) - pred(lo)
            assert d * sign >= -1e-9, (feat, d)


def test_risk_model_quality_and_reason_codes():
    assert risk_model.get_model().holdout_r2 > 0.85
    bad = {**_base(), "fire_hazard": 3, "lpg_or_fryer": 1, "extinguisher": 0, "wiring_concern": 1}
    good = {**_base(), "extinguisher": 1, "night_cover": 1, "vintage_years": 20}
    a_bad, a_good = risk_model.assess(bad), risk_model.assess(good)
    assert a_bad["score"] < a_good["score"] and a_bad["band"] in ("High", "Elevated")
    assert {r["feature"] for r in a_bad["reasons"]} & {"lpg_or_fryer", "fire_hazard", "wiring_concern", "extinguisher"}
    assert all(r["direction"] in ("raises", "lowers") for r in a_bad["reasons"])


def test_levers_only_suggest_real_improvements():
    f = {**_base(), "extinguisher": 1, "wiring_concern": 0, "night_cover": 1, "clutter": 0.1}
    assert risk_model.levers(f) == []
    f2 = {**f, "extinguisher": 0}
    assert [l["feature"] for l in risk_model.levers(f2)] == ["extinguisher"]


def test_illustrative_rate_card_sits_inside_public_price_range():
    """Sanity anchor, not a filing. Public quotes in Dec 2026 for a INR 5 lakh shop policy ran INR 530 to 3,198 a year
    (Digit from INR 530; ICICI Lombard from INR 250 for INR 3 lakh). A demo rate card far outside that would look made up."""
    for trade in CARD.fire_per_mille:
        out = ratecard.price(CARD, trade=trade, stock=400_000, fixtures=100_000, devices=0, staff=0, requested_loading=0.0)
        assert 530 <= out["total"] <= 3198, (trade, out["total"])


def test_score_is_finite_and_bounded():
    for rr in (0.3, 0.7, 1.0, 2.0, 10.0):
        assert 0 <= risk_model.suraksha_score(rr) <= 100
    assert math.isfinite(risk_model.requested_loading(1.4))
