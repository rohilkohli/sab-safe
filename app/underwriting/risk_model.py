"""Shop risk model: a small gradient-boosted model with monotonic constraints.

HONEST LIMITS
- The training data is SYNTHETIC. It is generated from hand-written actuarial assumptions
  (see _latent), so the model demonstrates the pipeline, the explanations and the guardrail.
  It does not contain real loss experience, and it must be retrained on the insurer's claims
  data before anyone relies on its output.
- Monotonic constraints stop it from learning silly directions (e.g. an extinguisher raising risk).
- Its output is only a REQUEST for a loading. ratecard.clamp_loading decides what is applied.
"""
from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split

FEATURES = ["fire_hazard", "lpg_or_fryer", "extinguisher", "wiring_concern", "vintage_years",
            "cv", "peak_ratio", "staff", "night_cover", "clutter"]
MONOTONIC = [1, 1, -1, 1, -1, 1, 1, 0, -1, 1]   # +1 raises risk, -1 lowers it, 0 free
REF = {"fire_hazard": 1, "lpg_or_fryer": 0, "extinguisher": 1, "wiring_concern": 0, "vintage_years": 8.0,
       "cv": 0.30, "peak_ratio": 1.2, "staff": 2, "night_cover": 0, "clutter": 0.30}
TRADE_HAZARD = {"pharmacy": 0, "kirana": 1, "electronics": 1, "garments": 2, "sweets": 3}
LOADING_SCALE = 0.6      # requested loading = LOADING_SCALE * (predicted relative risk - 1)
MODEL_VERSION = "risk-gbm-v1-synthetic"

LABELS = {
    "fire_hazard":    {"en": "Trade has a higher fire hazard", "hi": "इस व्यापार में आग का जोखिम ज़्यादा है", "good": "Trade has a lower fire hazard"},
    "lpg_or_fryer":   {"en": "LPG or fryer on the premises", "hi": "दुकान में गैस/कढ़ाई है", "good": "No open flame or fryer"},
    "extinguisher":   {"en": "No fire extinguisher", "hi": "फायर एक्सटिंग्विशर नहीं है", "good": "Fire extinguisher present"},
    "wiring_concern": {"en": "Wiring looks old or overloaded", "hi": "वायरिंग पुरानी या ओवरलोड लगती है", "good": "Wiring looks fine"},
    "vintage_years":  {"en": "Newer business", "hi": "नया कारोबार", "good": "Established business"},
    "cv":             {"en": "Uneven daily sales", "hi": "रोज़ की बिक्री में उतार-चढ़ाव", "good": "Steady daily sales"},
    "peak_ratio":     {"en": "Heavy festival-season stock", "hi": "त्योहार पर ज़्यादा स्टॉक", "good": "Even stock through the year"},
    "staff":          {"en": "More people on the premises", "hi": "दुकान में ज़्यादा लोग", "good": "Fewer people on the premises"},
    "night_cover":    {"en": "No night guard or CCTV", "hi": "रात में गार्ड/CCTV नहीं", "good": "Night guard or CCTV present"},
    "clutter":        {"en": "Cluttered shop floor", "hi": "दुकान में सामान बिखरा है", "good": "Tidy shop floor"},
}
ACTIONABLE = {"extinguisher": 1, "wiring_concern": 0, "night_cover": 1, "clutter": 0.2}
ACTION_TEXT = {
    "extinguisher":   {"en": "Install a fire extinguisher", "hi": "फायर एक्सटिंग्विशर लगवाएँ"},
    "wiring_concern": {"en": "Get the wiring checked and fixed", "hi": "वायरिंग ठीक करवाएँ"},
    "night_cover":    {"en": "Add a night guard or CCTV", "hi": "रात के लिए गार्ड या CCTV लगवाएँ"},
    "clutter":        {"en": "Clear the shop floor and keep exits free", "hi": "दुकान साफ़ रखें, रास्ता खुला रखें"},
}


def _latent(x: np.ndarray) -> np.ndarray:
    """Hand-written relative-risk surface (1.0 == a typical shop). The 'ground truth' we synthesise from."""
    z = (0.12 * (x[:, 0] - REF["fire_hazard"]) + 0.22 * (x[:, 1] - REF["lpg_or_fryer"])
         - 0.12 * (x[:, 2] - REF["extinguisher"]) + 0.18 * (x[:, 3] - REF["wiring_concern"])
         - 0.012 * (x[:, 4] - REF["vintage_years"]) + 0.35 * (x[:, 5] - REF["cv"])
         + 0.15 * (x[:, 6] - REF["peak_ratio"]) + 0.02 * (x[:, 7] - REF["staff"])
         - 0.05 * (x[:, 8] - REF["night_cover"]) + 0.20 * (x[:, 9] - REF["clutter"]))
    return np.exp(z)


def make_training_data(n: int = 6000, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    hazard = rng.choice([0, 1, 2, 3], size=n, p=[0.10, 0.45, 0.28, 0.17])
    lpg = (rng.random(n) < np.where(hazard == 3, 0.8, 0.12)).astype(float)
    ext = (rng.random(n) < 0.35).astype(float)
    wiring = (rng.random(n) < 0.25).astype(float)
    vint = np.clip(rng.gamma(3.0, 3.0, n), 0.5, 40)
    cv = np.clip(rng.normal(0.30, 0.09, n), 0.08, 0.7)
    peak = np.clip(1 + rng.gamma(2.0, 0.12, n), 1.0, 2.2)
    staff = rng.integers(0, 9, n).astype(float)
    night = (rng.random(n) < 0.25).astype(float)
    clutter = np.clip(rng.beta(2.2, 4.0, n), 0, 1)
    x = np.column_stack([hazard, lpg, ext, wiring, vint, cv, peak, staff, night, clutter]).astype(float)
    y = _latent(x) * np.exp(rng.normal(0, 0.05, n))
    return x, y


@dataclass
class TrainedModel:
    model: HistGradientBoostingRegressor
    holdout_r2: float
    n_train: int
    artifact_sha256: str = ""


_lock = threading.Lock()
_cached: TrainedModel | None = None


def _compute_artifact_digest(holdout_r2: float, n_train: int) -> str:
    spec = {
        "version": MODEL_VERSION,
        "features": FEATURES,
        "monotonic": MONOTONIC,
        "ref": REF,
        "loading_scale": LOADING_SCALE,
        "n_train": n_train,
        "holdout_r2": round(holdout_r2, 6),
    }
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def get_model() -> TrainedModel:
    global _cached
    with _lock:
        if _cached is None:
            x, y = make_training_data()
            xtr, xte, ytr, yte = train_test_split(x, y, test_size=0.2, random_state=0)
            m = HistGradientBoostingRegressor(monotonic_cst=MONOTONIC, max_depth=4, max_iter=200,
                                              learning_rate=0.07, random_state=0)
            m.fit(xtr, ytr)
            r2 = float(r2_score(yte, m.predict(xte)))
            _cached = TrainedModel(m, r2, len(xtr), _compute_artifact_digest(r2, len(xtr)))
        return _cached


def features_from(trade: str, vintage_years: float, cv: float, peak_ratio: float, answers: dict,
                  clutter: float, lpg: bool, extinguisher: bool, wiring: bool) -> dict:
    return {
        "fire_hazard": TRADE_HAZARD[trade], "lpg_or_fryer": float(lpg), "extinguisher": float(extinguisher),
        "wiring_concern": float(wiring), "vintage_years": float(vintage_years), "cv": float(cv),
        "peak_ratio": float(peak_ratio), "staff": float(answers.get("staff", 2)),
        "night_cover": float(bool(answers.get("night_cover", False))), "clutter": float(clutter),
    }


def _predict(rows: list[dict]) -> np.ndarray:
    x = np.array([[r[f] for f in FEATURES] for r in rows], dtype=float)
    return np.maximum(0.3, get_model().model.predict(x))


FIRE_ONLY = ("fire_hazard", "lpg_or_fryer", "extinguisher", "wiring_concern")


def without_fire_factors(feats: dict) -> dict:
    """The same shop with the fire-only answers set to the typical-shop reference.

    Used to price a package that has no fire section: the merchant's gas cylinder or old wiring must not raise the
    premium on theft, devices, staff or liability cover. The passport still shows the real fire answers (they matter
    for safety coaching); only the price ignores them."""
    return {**feats, **{f: REF[f] for f in FIRE_ONLY}}


def requested_loading(relative_risk: float) -> float:
    return LOADING_SCALE * (relative_risk - 1.0)


def suraksha_score(relative_risk: float) -> int:
    """0-100, higher is safer. A typical shop (relative risk 1.0) scores 70."""
    return int(round(min(100, max(0, 70 - 45 * math.log(max(relative_risk, 1e-6))))))


def band(score: int) -> str:
    return "Strong" if score >= 75 else "Standard" if score >= 55 else "Elevated" if score >= 40 else "High"


def assess(feats: dict) -> dict:
    """Relative risk, requested loading and per-feature reason codes (swap-to-reference deltas)."""
    rows = [feats] + [{**feats, f: REF[f]} for f in FEATURES]
    preds = _predict(rows)
    rr = float(preds[0])
    reasons = []
    for i, f in enumerate(FEATURES):
        delta = rr - float(preds[i + 1])          # >0: this feature pushes risk up versus a typical shop
        if abs(delta) < 0.012:
            continue
        up = delta > 0
        reasons.append({"feature": f, "delta": round(delta, 3), "direction": "raises" if up else "lowers",
                        "text_en": LABELS[f]["en"] if up else LABELS[f]["good"],
                        "text_hi": LABELS[f]["hi"] if up else LABELS[f]["good"]})
    reasons.sort(key=lambda r: -abs(r["delta"]))
    score = suraksha_score(rr)
    return {"model_version": MODEL_VERSION, "relative_risk": round(rr, 3), "score": score, "band": band(score),
            "requested_loading": round(requested_loading(rr), 4), "reasons": reasons[:4],
            "holdout_r2_synthetic": round(get_model().holdout_r2, 3)}


def levers(feats: dict) -> list[dict]:
    """What the merchant can change, and how much each change lowers modelled risk."""
    base = float(_predict([feats])[0])
    out = []
    for f, best in ACTIONABLE.items():
        cur = feats[f]
        better = cur > best if f == "clutter" else cur != best
        if not better:
            continue
        new = float(_predict([{**feats, f: best}])[0])
        out.append({"feature": f, "text_en": ACTION_TEXT[f]["en"], "text_hi": ACTION_TEXT[f]["hi"],
                    "risk_reduction_pct": round(100 * (base - new) / base, 1),
                    "new_requested_loading": round(requested_loading(new), 4)})
    out.sort(key=lambda a: -a["risk_reduction_pct"])
    return out


def fix_all(feats: dict) -> dict:
    """The same shop with every actionable item fixed (used for the 'fix these and save' view)."""
    fixed = dict(feats)
    for f, best in ACTIONABLE.items():
        fixed[f] = min(fixed[f], best) if f == "clutter" else best
    return fixed
