"""Synthetic Paytm-merchant personas and Soundbox settlement history.

Nothing here is real merchant data. In production the same fields would come from the
merchant's Paytm profile and settlement ledger, with the merchant's consent.
"""
from __future__ import annotations

import datetime as dt
import zlib

import numpy as np

# How strongly each trade's sales spike in its festival season (assumption, used only to
# shape the synthetic series so the peak-season logic has something to detect).
PEAK_AMPLITUDE = {"kirana": 0.25, "sweets": 0.9, "electronics": 0.5, "garments": 0.7, "pharmacy": 0.05}

MERCHANTS: dict[str, dict] = {
    "sharma-general": {
        "id": "sharma-general", "name": "Sharma General Store", "owner": "Rakesh Sharma",
        "trade": "kirana", "city": "Agra", "city_tier": 2, "vintage_years": 7.0,
        "default_language": "hinglish", "soundbox_id": "SB-AG-1042",
        "avg_daily_digital": 7200, "volatility": 0.26,
        "fixtures_value": 120000, "devices_value": 45000,
    },
    "gupta-mithai": {
        "id": "gupta-mithai", "name": "Gupta Mithai Bhandar", "owner": "Anil Gupta",
        "trade": "sweets", "city": "Agra", "city_tier": 2, "vintage_years": 15.0,
        "default_language": "hi", "soundbox_id": "SB-AG-2210",
        "avg_daily_digital": 9800, "volatility": 0.34,
        "fixtures_value": 260000, "devices_value": 60000,
    },
    "raj-electronics": {
        "id": "raj-electronics", "name": "Raj Electronics", "owner": "Raj Malhotra",
        "trade": "electronics", "city": "Lucknow", "city_tier": 1, "vintage_years": 4.0,
        "default_language": "en", "soundbox_id": "SB-LK-0771",
        "avg_daily_digital": 15500, "volatility": 0.38,
        "fixtures_value": 180000, "devices_value": 90000,
    },
    "jain-medical": {
        "id": "jain-medical", "name": "Jain Medical Hall", "owner": "Sunita Jain",
        "trade": "pharmacy", "city": "Kanpur", "city_tier": 2, "vintage_years": 11.0,
        "default_language": "hinglish", "soundbox_id": "SB-KN-0530",
        "avg_daily_digital": 9100, "volatility": 0.18,
        "fixtures_value": 150000, "devices_value": 50000,
    },
    "fashion-corner": {
        "id": "fashion-corner", "name": "Fashion Corner", "owner": "Pooja Arora",
        "trade": "garments", "city": "Delhi", "city_tier": 1, "vintage_years": 3.0,
        "default_language": "hinglish", "soundbox_id": "SB-DL-3392",
        "avg_daily_digital": 12400, "volatility": 0.42,
        "fixtures_value": 200000, "devices_value": 55000,
    },
}

_WEEKDAY = [0.92, 0.95, 0.97, 1.0, 1.08, 1.22, 1.06]  # Mon..Sun, weekend-leaning


def list_merchants() -> list[dict]:
    return [
        {k: m[k] for k in ("id", "name", "owner", "trade", "city", "vintage_years", "default_language", "soundbox_id")}
        for m in MERCHANTS.values()
    ]


def get_merchant(merchant_id: str) -> dict:
    if merchant_id not in MERCHANTS:
        raise KeyError(f"unknown merchant: {merchant_id}")
    return dict(MERCHANTS[merchant_id])


def settlement_series(merchant_id: str, days: int = 180, today: dt.date | None = None) -> list[dict]:
    """Deterministic daily digital-settlement series ending yesterday."""
    m = MERCHANTS[merchant_id]
    today = today or dt.date.today()
    rng = np.random.default_rng(zlib.crc32(merchant_id.encode()))
    amp = PEAK_AMPLITUDE[m["trade"]]
    center = days - 40  # festival-season bump, ~40 days before today
    out = []
    for i in range(days):
        d = today - dt.timedelta(days=days - i)
        base = m["avg_daily_digital"] * (1 + 0.0004 * i)
        bump = 1 + amp * float(np.exp(-(((i - center) / 12.0) ** 2)))
        noise = float(rng.lognormal(mean=-0.5 * m["volatility"] ** 2, sigma=m["volatility"]))
        amount = base * _WEEKDAY[d.weekday()] * bump * noise
        out.append({"date": d.isoformat(), "amount": int(round(amount, -1))})
    return out
