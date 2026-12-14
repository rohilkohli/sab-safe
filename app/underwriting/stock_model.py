"""Estimate how much stock a shop holds from its digital settlements.

Idea: stock ~ daily cost of goods x days of inventory. Digital settlements are only a share
of total sales, so we return a range, not a point.

All trade parameters below are ASSUMPTIONS for the prototype (rough trade benchmarks), to be
replaced with calibrated values from pilot data. They are not sourced statistics.
"""
from __future__ import annotations

import math

TRADE_PARAMS = {
    #  gross margin, inventory days, (low, high) share of sales that is digital
    "kirana":      {"margin": 0.12, "stock_days": 18, "digital_share": (0.45, 0.75)},
    "sweets":      {"margin": 0.30, "stock_days": 6,  "digital_share": (0.40, 0.70)},
    "electronics": {"margin": 0.10, "stock_days": 35, "digital_share": (0.50, 0.85)},
    "garments":    {"margin": 0.35, "stock_days": 60, "digital_share": (0.50, 0.80)},
    "pharmacy":    {"margin": 0.18, "stock_days": 30, "digital_share": (0.40, 0.70)},
}

# Share of the swing between a normal week and the peak week that shows up as extra stock.
PEAK_STOCK_PASS_THROUGH = 0.6


def _stock_for(typical_daily: float, trade: str, share: float) -> float:
    p = TRADE_PARAMS[trade]
    sales_daily = typical_daily / share
    return sales_daily * (1 - p["margin"]) * p["stock_days"]


def round_up(value: float, step: int = 25_000) -> int:
    return int(math.ceil(value / step) * step)


def estimate_stock(typical_daily: float, trade: str) -> dict:
    """Return {low, mid, high} stock value in INR for a trade and typical daily digital sales."""
    lo_share, hi_share = TRADE_PARAMS[trade]["digital_share"]
    mid_share = (lo_share + hi_share) / 2
    return {
        "low": round(_stock_for(typical_daily, trade, hi_share)),    # high digital share -> lower total sales
        "mid": round(_stock_for(typical_daily, trade, mid_share)),
        "high": round(_stock_for(typical_daily, trade, lo_share)),
    }


def peak_topup(stock_mid: float, peak_ratio: float) -> int:
    """Extra stock value to cover in peak season (INR), 0 if the shop has no real peak."""
    if peak_ratio < 1.15:
        return 0
    return round_up(stock_mid * (peak_ratio - 1.0) * PEAK_STOCK_PASS_THROUGH, 10_000)


def underinsurance_warning(declared: float | None, estimate_mid: float) -> bool:
    return declared is not None and declared < 0.7 * estimate_mid
