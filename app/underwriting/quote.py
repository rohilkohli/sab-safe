"""Combine merchant profile, settlement features, answers and photo observations into a
Risk Passport and a quote. Pure functions: no I/O, easy to test."""
from __future__ import annotations

from . import ratecard, risk_model, settlement, stock_model

REFERRAL_MARGIN = 0.10        # requested loading this far above the filed ceiling triggers a referral
OVERDECLARE_FACTOR = 1.25     # sum insured on stock is capped at 1.25 x the high estimate without stock proof


def merge_observations(answers: dict, photo: dict | None) -> tuple[dict, list[dict]]:
    """Reconcile what the merchant said with what the photo shows. Conservative where they disagree."""
    flags: list[dict] = []
    photo = photo or {}
    if photo and photo.get("baseline_reused_elsewhere") is True:
        flags.append({"code": "baseline_photo_reused",
                      "text": "This shop photo matches another merchant's photo; photo-based discounts were not applied and a surveyor check is needed."})
        photo = {}
    elif photo and (photo.get("image_quality_ok") is False or photo.get("is_shop_interior") is False):
        flags.append({"code": "photo_unusable",
                      "text": "The photo was not usable (too dark or blurry, or not a shop interior); it did not change the price. A clearer photo may lower it."})
        photo = {}
    lpg = bool(answers.get("lpg_or_fryer"))
    ext = bool(answers.get("extinguisher"))
    wiring = bool(answers.get("wiring_concern"))
    if photo.get("lpg_cylinder_visible") is True and not lpg:
        lpg = True
        flags.append({"code": "photo_shows_lpg", "text": "Photo shows a gas cylinder or fryer; treated as present."})
    if photo.get("extinguisher_visible") is True and not ext:
        ext = True
    if ext and photo.get("extinguisher_visible") is False:
        flags.append({"code": "extinguisher_unverified",
                      "text": "Extinguisher declared but not visible in the photo; surveyor to confirm."})
    if photo.get("wiring_concern") is True:
        wiring = True
    clutter = photo.get("clutter")
    ok = isinstance(clutter, (int, float)) and not isinstance(clutter, bool) and clutter == clutter
    clutter = float(min(1, max(0, clutter))) if ok else 0.30
    return {"lpg": lpg, "extinguisher": ext, "wiring": wiring, "clutter": clutter}, flags


def sum_insured_stock(est: dict, declared: float | None) -> tuple[int, list[dict]]:
    flags: list[dict] = []
    mid = stock_model.round_up(est["mid"])
    if declared is None:
        return mid, flags
    declared = float(declared)
    cap = stock_model.round_up(est["high"] * OVERDECLARE_FACTOR)
    if declared > cap:
        flags.append({"code": "stock_above_estimate",
                      "text": f"Declared stock is above what settlements support; capped at INR {cap:,} until stock proof is shared."})
        return cap, flags
    if stock_model.underinsurance_warning(declared, est["mid"]):
        flags.append({"code": "underinsured",
                      "text": "Declared stock is well below the estimate. In a claim the insurer may pay proportionately less (average clause)."})
    return stock_model.round_up(declared, 5_000), flags


def build(merchant: dict, series: list[dict], answers: dict, photo: dict | None,
          card: ratecard.FiledRateCard = ratecard.DEFAULT_CARD) -> dict:
    summary = settlement.summarize(series)
    est = stock_model.estimate_stock(summary["typical_daily"], merchant["trade"])
    declared = None if answers.get("stock_confirmed", True) else answers.get("stock_value_inr")
    stock_si, stock_flags = sum_insured_stock(est, declared)
    merged, obs_flags = merge_observations(answers, photo)

    feats = risk_model.features_from(merchant["trade"], merchant["vintage_years"], summary["cv"], summary["peak_ratio"],
                                     answers, merged["clutter"], merged["lpg"], merged["extinguisher"], merged["wiring"])
    assessment = risk_model.assess(feats)
    staff = int(answers.get("staff", 2))
    topup_si = stock_model.peak_topup(est["mid"], summary["peak_ratio"])

    # Fire is left out when the lender already insures the shop. The price then ignores fire-only answers.
    include_fire = not bool(answers.get("existing_fire_cover"))
    if not include_fire:
        priced = risk_model.assess(risk_model.without_fire_factors(feats))
        assessment = {**assessment, "requested_loading": priced["requested_loading"],
                      "loading_note": "Fire is not in this quote (your lender covers it), so fire answers did not change the price."}

    quote = ratecard.price(card, trade=merchant["trade"], stock=stock_si, fixtures=merchant["fixtures_value"],
                           devices=merchant["devices_value"], staff=staff,
                           requested_loading=assessment["requested_loading"], peak_topup_si=topup_si, include_fire=include_fire)

    # What would the premium be if the merchant fixed everything actionable?
    advice = risk_model.levers(feats)
    fixed_feats = risk_model.fix_all(feats)
    fixed_assess = risk_model.assess(fixed_feats if include_fire else risk_model.without_fire_factors(fixed_feats))
    fixed_quote = ratecard.price(card, trade=merchant["trade"], stock=stock_si, fixtures=merchant["fixtures_value"],
                                 devices=merchant["devices_value"], staff=staff,
                                 requested_loading=fixed_assess["requested_loading"], include_fire=include_fire)
    if_fixed = {"score": fixed_assess["score"], "band": fixed_assess["band"],
                "requested_loading": fixed_assess["requested_loading"],
                "applied_loading": fixed_quote["guardrail"]["applied"],
                "total": fixed_quote["total"], "annual_saving_inr": max(0, quote["total"] - fixed_quote["total"]),
                "still_clamped": fixed_quote["guardrail"]["clamped"]}

    # The model may ask for far more loading than the filed band allows. We never price past the band,
    # so a large gap goes to a human underwriter / surveyor instead of being silently absorbed.
    gap = assessment["requested_loading"] - card.loading_max
    non_finite = bool(quote["guardrail"].get("non_finite"))
    need_referral = gap > REFERRAL_MARGIN or non_finite
    referral = {"required": need_referral,
                "reason": ("Modelled risk is well above what the filed rate band can price, or could not be computed; "
                           "cover is offered at the filed ceiling and a surveyor visit is recommended.") if need_referral else None}

    cover_flags: list[dict] = []
    if not include_fire:
        cover_flags.append({"code": "fire_covered_by_lender",
                            "text": "Fire cover is not in this quote because you told us your lender's policy already covers it. "
                                    "Check that it covers your stock and is still in force."})
    elif answers.get("existing_cover_unsure"):
        cover_flags.append({"code": "fire_cover_unsure",
                            "text": "You were not sure about an existing fire policy, so fire cover is included for now. "
                                    "Ask your bank before you pay, so you do not pay twice."})

    return {
        "settlement": {k: summary[k] for k in ("days", "typical_daily", "peak_ratio", "cv", "trend_30d", "weekly")},
        "stock_estimate": {**est, "sum_insured": stock_si, "peak_topup_si": topup_si},
        "merged": merged,
        "passport": {**assessment, "advice": advice, "if_fixed": if_fixed, "referral": referral, "fire_included": include_fire},
        "quote": quote,
        "flags": cover_flags + stock_flags + obs_flags,
        "answers_used": {"staff": staff, "night_cover": bool(answers.get("night_cover", False)),
                         "stock_declared": declared},
    }
