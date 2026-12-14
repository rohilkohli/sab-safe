"""Pilot console: one pre-registered metric and a decision rule.

Metric: offer-to-paid conversion = merchants who paid / merchants who were shown a quote.
Rule (set BEFORE the pilot): PROVE if rate >= 3% with a 95% lower bound >= 1%;
KILL if rate < 1%; otherwise ITERATE. Fewer than PILOT_MIN_OFFERS offers = INSUFFICIENT SAMPLE.
The seeded cohort below is SIMULATED to make the console non-empty; it is labelled everywhere
and is not evidence for anything.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np

from . import config

SIM_STARTED, SIM_CONSENTED, SIM_OFFERS, SIM_PAID = 3000, 2300, 1200, 31   # 31/1200 = 2.6%


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - m) / d), min(1.0, (c + m) / d)


def verdict(offers: int, paid: int) -> dict:
    lo, hi = wilson(paid, offers)
    rate = paid / offers if offers else 0.0
    if offers < config.PILOT_MIN_OFFERS:
        v = "INSUFFICIENT SAMPLE"
    elif rate >= config.PILOT_PROVE_AT and lo >= config.PILOT_KILL_BELOW:
        v = "PROVE"
    elif rate < config.PILOT_KILL_BELOW:
        v = "KILL"
    else:
        v = "ITERATE"
    return {"offers": offers, "paid": paid, "rate": round(rate, 4), "ci95": [round(lo, 4), round(hi, 4)], "verdict": v}


def seed_simulated(store) -> bool:
    if store.event_counts().get("quote_shown", {}).get("simulated"):
        return False
    rng = np.random.default_rng(11)
    base = dt.datetime.now() - dt.timedelta(days=30)
    rows = []
    paid_idx = set(rng.choice(SIM_OFFERS, SIM_PAID, replace=False).tolist())
    for i in range(SIM_STARTED):
        sid = f"sim{i}"
        ts = (base + dt.timedelta(minutes=int(i * 14))).replace(microsecond=0).isoformat()
        rows.append((sid, "started", 1, ts))
        if i < SIM_CONSENTED:
            rows.append((sid, "consented", 1, ts))
        if i < SIM_OFFERS:
            rows.append((sid, "quote_shown", 1, ts))
            if i in paid_idx:
                rows.append((sid, "paid", 1, ts))
    store.bulk_events(rows)
    return True


def report(store) -> dict:
    counts = store.event_counts()

    def side(kind: str) -> dict:
        g = lambda e: counts.get(e, {}).get(kind, 0)  # noqa: E731
        funnel = [{"stage": s, "n": g(s)} for s in ("started", "consented", "quote_shown", "paid")]
        return {"funnel": funnel, **verdict(g("quote_shown"), g("paid"))}

    return {
        "metric": "offer-to-paid conversion within the pilot window",
        "rule": {"prove_at": config.PILOT_PROVE_AT, "kill_below": config.PILOT_KILL_BELOW,
                 "min_offers": config.PILOT_MIN_OFFERS,
                 "text": "PROVE if rate >= 3% and the 95% lower bound >= 1%. KILL if rate < 1%. Otherwise ITERATE. Fewer than 1,000 offers: insufficient sample."},
        "simulated": side("simulated"), "live": side("live"),
        "note": "The simulated cohort is synthetic and only fills the console. Live counts are sessions run in this demo instance.",
    }
