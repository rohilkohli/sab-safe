"""Photo-first claims triage.

The output is a ROUTE for a human, never a decision:
  fast_track  - evidence is clean and the amount is small: recommend same-day assessment
  needs_info  - one thing is missing or unclear: ask the claimant for exactly that
  surveyor    - hard flag, several soft flags, an amount above the fast-track limit, or an amount above the
                statutory line where a licensed surveyor is mandatory (Insurance Act s.64UM; configurable)
Nothing is ever auto-rejected. Signals are screening evidence, not proof of fraud, and every
signal says what it measured. Thresholds are prototype values to be tuned on real claims.
"""
from __future__ import annotations

import datetime as dt
import hashlib

from .. import config
from . import imaging

DUP_HAMMING = 5            # perceptual-hash distance at or below this = same picture
# Fire/water change the picture drastically, so the same-place test is looser for them.
NCC_DIFFERENT_PREMISES = {"fire": 0.10, "water": 0.10, "theft": 0.30, "other": 0.20}
BRIGHTNESS_DROP_FIRE = 0.88      # fire/water damage should darken the scene vs baseline
DARK_FRACTION_RISE_FIRE = 0.04
EDGE_DROP_THEFT = 0.12           # emptied shelves lose edge detail vs baseline
EARLY_CLAIM_HOURS = 24
VAGUE_DESCRIPTION_CHARS = 15
LOSS_TYPES = ("fire", "theft", "water", "other")
LINE_FOR_LOSS = {"fire": "fire", "water": "fire", "theft": "burglary", "other": "fire"}


def _sig(code: str, severity: str, text: str, **evidence) -> dict:
    return {"code": code, "severity": severity, "text": text, "evidence": evidence}


def _inr(n: float) -> str:
    """Indian digit grouping for reasons shown to merchants and reviewers: 100000 -> 1,00,000."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail, groups = s[:-3], s[-3:], []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def triage(*, loss_type: str, amount: float, description: str, claim_bytes: bytes, baseline_bytes: bytes | None,
           policy: dict, known_photos: list[dict], vlm: dict | None, now: dt.datetime | None = None) -> dict:
    """known_photos: [{owner: 'same'|'other', kind, dhash(int), sha256}] stored photos to compare against."""
    now = now or dt.datetime.now()
    sigs: list[dict] = []
    ev: dict = {}
    claim_img = imaging.load(claim_bytes)
    q = imaging.quality(claim_img)
    mh = imaging.multi_dhash(claim_img)
    h = mh["full"]
    claim_hashes = (mh["full"], mh["flip"], mh["crop"])
    ev["quality"] = q
    ev["dhash"] = f"{h:016x}"

    forensics = imaging.detect_software_tamper(claim_bytes)
    ev["forensics"] = forensics
    if forensics["ai_marker"]:
        sigs.append(_sig("ai_generated_marker", "hard",
                         f"Photo metadata indicates an AI image generator ({forensics['editor']}); a surveyor must verify the premises.",
                         **forensics))
    elif forensics["flagged"]:
        sigs.append(_sig("photo_edited_software", "soft",
                         f"Photo metadata shows editing software ({forensics['editor']}); please share the original photo.",
                         **forensics))

    ela = imaging.ela_score(claim_bytes)
    ev["ela_ratio"] = ela
    if ela >= 25.0:
        sigs.append(_sig("ela_anomaly", "soft",
                         "Compression error levels look uneven across the photo; a human reviewer should check for edits.",
                         ela_ratio=ela))

    if loss_type not in LOSS_TYPES:
        sigs.append(_sig("unknown_loss_type", "soft", f"Loss type '{loss_type}' is not recognised."))

    # 1. Re-used pictures. Near-duplicates (including horizontal flips and center crops) of another merchant's photo
    #    or of an earlier claim photo are hard flags; an exact copy of the onboarding file is a hard flag.
    sha = hashlib.sha256(claim_bytes).hexdigest()
    for kp in known_photos:
        known_hashes = [int(kp["dhash"])]
        for extra in ("flip_dhash", "crop_dhash"):
            if kp.get(extra) is not None:
                known_hashes.append(int(kp[extra]))
        d = min(imaging.hamming(ch, kh) for ch in claim_hashes for kh in known_hashes)
        if d <= DUP_HAMMING and kp.get("owner") == "other":
            sigs.append(_sig("photo_reused_elsewhere", "hard",
                             "This photo matches one already filed by another merchant.", hamming=d))
            break
        if d <= DUP_HAMMING and kp.get("kind") == "claim":
            sigs.append(_sig("photo_reused_own_claim", "hard", "This photo was already used in an earlier claim.", hamming=d))
            break
        if kp.get("kind") == "baseline" and kp.get("sha256") == sha:
            sigs.append(_sig("photo_is_baseline", "hard",
                             "The claim photo is the exact onboarding file; it cannot show new damage.", hamming=d))
            break

    # 2. Photo metadata
    exif = imaging.exif_info(claim_bytes)
    ev["exif"] = exif
    start = dt.datetime.fromisoformat(policy["start_at"])
    if exif["datetime"]:
        try:
            taken = dt.datetime.strptime(exif["datetime"], "%Y:%m:%d %H:%M:%S")
            if taken < start:
                sigs.append(_sig("photo_taken_before_cover", "hard",
                                 "The photo was taken before the policy started; damage may pre-date cover.",
                                 taken=taken.isoformat(), policy_start=start.isoformat()))
        except ValueError:
            sigs.append(_sig("exif_unparseable", "info", "The photo's capture time could not be read, so it was not checked against the policy start."))
    else:
        sigs.append(_sig("no_exif", "info", "No capture time in the photo (common when sent via chat apps). Not counted against the claim."))

    # 3. Policy timing
    hours = (now - start).total_seconds() / 3600
    ev["hours_since_cover_start"] = round(hours, 1)
    if hours < EARLY_CLAIM_HOURS:
        sigs.append(_sig("early_claim", "soft", f"Claim filed {hours:.1f} hours after cover started.", hours=round(hours, 1)))

    # 4. Quality and description
    if not q["ok"]:
        sigs.append(_sig("photo_quality_poor", "soft", "The photo is too dark, bright or blurry to assess.", **q))
    if len((description or "").strip()) < VAGUE_DESCRIPTION_CHARS:
        sigs.append(_sig("description_vague", "soft", "The description is very short."))

    # 5. Comparison with the onboarding baseline
    if baseline_bytes:
        base = imaging.load(baseline_bytes)
        corr = imaging.ncc(base, claim_img)
        ev["ncc_vs_baseline"] = round(corr, 3)
        if corr < NCC_DIFFERENT_PREMISES.get(loss_type, 0.20):
            sigs.append(_sig("different_premises", "soft", "The photo does not look like the shop in the onboarding photo.", ncc=round(corr, 3)))
        else:
            if loss_type in ("fire", "water"):
                ratio = imaging.mean_brightness(claim_img) / max(1.0, imaging.mean_brightness(base))
                rise = imaging.dark_fraction(claim_img) - imaging.dark_fraction(base)
                ev["brightness_ratio"], ev["dark_fraction_rise"] = round(ratio, 3), round(rise, 3)
                if ratio > BRIGHTNESS_DROP_FIRE and rise < DARK_FRACTION_RISE_FIRE:
                    sigs.append(_sig("damage_not_visible", "soft", "No visible darkening or soot compared with the onboarding photo.",
                                     brightness_ratio=round(ratio, 3), dark_fraction_rise=round(rise, 3)))
            elif loss_type == "theft":
                e0, e1 = imaging.edge_density(base), imaging.edge_density(claim_img)
                drop = (e0 - e1) / e0 if e0 > 0 else 0.0
                ev["edge_drop"] = round(drop, 3)
                if drop < EDGE_DROP_THEFT:
                    sigs.append(_sig("damage_not_visible", "soft", "Shelves look as full as in the onboarding photo.", edge_drop=round(drop, 3)))
    else:
        sigs.append(_sig("no_baseline", "soft", "No onboarding photo to compare against."))

    # 6. Vision-model second opinion (soft signal only)
    vlm_checks = ("same_premises_as_baseline", "damage_visible", "consistent_with_loss_type", "consistent_with_description")
    if vlm and all(vlm.get(k) is None for k in vlm_checks):
        sigs.append(_sig("vision_model_inconclusive", "info", "The vision model could not judge this photo; only the rule-based checks were applied."))
        vlm = None
    if vlm:
        ev["vlm"] = {k: vlm.get(k) for k in ("source", "model", "summary", "calibrated", "damage_severity") if vlm.get(k) is not None}
        bad = [k for k in ("same_premises_as_baseline", "damage_visible", "consistent_with_loss_type", "consistent_with_description")
               if vlm.get(k) is False]
        if bad:
            sigs.append(_sig("vision_model_inconsistent", "soft",
                             "The vision model found the photo inconsistent with the claim: " + ", ".join(b.replace("_", " ") for b in bad) + ".",
                             fields=bad, concerns=vlm.get("concerns", [])))

    # 7. Amount checks
    si = (policy.get("sum_insured") or {}).get(LINE_FOR_LOSS.get(loss_type, "fire"), 0)
    ev["sum_insured_line"] = si
    if si and amount > si:
        sigs.append(_sig("amount_above_sum_insured", "info", f"Claimed INR {amount:,.0f} is above the INR {si:,.0f} sum insured; any payout is capped at the sum insured.",
                         amount=amount, sum_insured=si))
    stock_est = (policy.get("stock_estimate_mid") or 0)
    if stock_est and amount > stock_est:
        sigs.append(_sig("amount_high_vs_stock", "soft", "The claim is larger than the estimated stock value.", amount=amount, stock_estimate=stock_est))

    hard = [s for s in sigs if s["severity"] == "hard"]
    soft = [s for s in sigs if s["severity"] == "soft"]
    requests: list[str] = []
    if hard:
        route, reason = "surveyor", "A hard evidence flag needs a surveyor. The claim is not rejected."
    elif len(soft) >= 2:
        route, reason = "surveyor", "Several soft flags together; a surveyor should look."
    elif len(soft) == 1:
        route, reason = "needs_info", "One item is unclear; ask the claimant for it."
        code = soft[0]["code"]
        requests.append({"photo_quality_poor": "Please send a clear, well-lit photo of the damage.",
                         "description_vague": "Please describe what happened, what was lost and roughly when.",
                         "no_baseline": "Please send a photo of the shop and the damaged area.",
                         "damage_not_visible": "Please send a closer photo showing the damage.",
                         "early_claim": "Please share how and when the loss was discovered."}.get(code, "Please share more detail about the loss."))
    elif amount <= config.FAST_TRACK_LIMIT_INR:
        route, reason = "fast_track", f"Evidence is clean and the amount is within INR {_inr(config.FAST_TRACK_LIMIT_INR)}. Recommend same-day assessment."
    else:
        route, reason = "surveyor", (f"Evidence is clean but the amount is above the INR {_inr(config.FAST_TRACK_LIMIT_INR)} fast-track limit. "
                                     f"A licensed surveyor is not legally required below INR {_inr(config.SURVEYOR_MANDATORY_ABOVE_INR)}, "
                                     "so the insurer's claims officer can review the AI evidence pack.")

    # Law, not preference: above the statutory line a licensed surveyor must assess the loss (Insurance Act s.64UM).
    # The AI cannot lower this bar. It still prepares the evidence file, and any info requests above stay attached.
    surveyor_mandatory = amount > config.SURVEYOR_MANDATORY_ABOVE_INR
    if surveyor_mandatory:
        said = (f"The amount is above INR {_inr(config.SURVEYOR_MANDATORY_ABOVE_INR)}, so a licensed surveyor is required "
                "(Insurance Act s.64UM). The AI only prepares the file.")
        # Keep the evidence reason when there is one (flags, missing info). Drop the "claims officer can review" line:
        # it only applies below the statutory line, so keeping it would contradict the sentence above.
        clean_over_limit = not hard and len(soft) == 0
        reason = said if clean_over_limit else f"{said} {reason}"
        route = "surveyor"

    return {"route": route, "reason": reason, "signals": sigs, "evidence": ev, "requests": requests,
            "fast_track_limit_inr": config.FAST_TRACK_LIMIT_INR,
            "surveyor_mandatory": surveyor_mandatory, "surveyor_mandatory_above_inr": config.SURVEYOR_MANDATORY_ABOVE_INR,
            "human_review_required": True, "auto_reject": False,
            "dhash_int": h}
