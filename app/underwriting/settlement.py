"""Turn a daily settlement series into underwriting features."""
from __future__ import annotations

import numpy as np


def summarize(series: list[dict]) -> dict:
    """Features from daily digital settlements (INR).

    typical_daily: median weekly sales / 7. Robust to festival spikes, so the stock estimate
                   reflects a normal week instead of the peak.
    peak_ratio:    90th-percentile weekly sales / median weekly sales (>= 1).
    cv:            coefficient of variation of daily sales over the last 90 days.
    trend_30d:     last-30-day mean vs the prior 60 days.
    """
    amounts = np.array([float(d["amount"]) for d in series], dtype=float)
    if amounts.size < 28:
        raise ValueError("need at least 28 days of settlements")
    trim = amounts.size % 7
    weekly = amounts[trim:].reshape(-1, 7).sum(axis=1)
    last90 = amounts[-90:]
    median_week = float(np.median(weekly))
    peak_ratio = float(np.percentile(weekly, 90) / median_week) if median_week > 0 else 1.0
    prior = amounts[-90:-30].mean() if amounts.size >= 90 else amounts[:-30].mean()
    return {
        "days": int(amounts.size),
        "typical_daily": median_week / 7.0,
        "peak_ratio": max(1.0, peak_ratio),
        "cv": float(last90.std() / last90.mean()) if last90.mean() > 0 else 0.0,
        "trend_30d": float(amounts[-30:].mean() / prior - 1.0) if prior > 0 else 0.0,
        "weekly": [round(float(w)) for w in weekly[-26:]],
    }
