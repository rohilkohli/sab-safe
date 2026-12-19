"""Score a reader (Gemini, Claude or the offline rules) against the golden set.

Nothing here touches the store, the audit log or a session: it calls `provider.extract` directly and compares.
The numbers are honest about their limits: a small hand-labelled set, scored per field, with fallbacks to the
offline rules counted separately so a degraded run is never reported as the model's accuracy.
"""
from __future__ import annotations

import datetime as dt
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .. import flow
from ..ai.base import Provider, validate_fields
from .golden import GOLDEN, Case

# "not unsure" is the default, so a reader that says it explicitly is not inventing anything.
IGNORED_EXTRAS = {("existing_cover_unsure", False)}
DISCLAIMER = ("Sentences written by the team and labelled by hand. A small check, not an independent benchmark. "
              "Run it again after switching reader (Gemini, Claude or offline rules) to compare them.")


def _pct(num: float, den: float) -> float | None:
    return round(100.0 * num / den, 1) if den else None


def _percentile(sorted_vals: list[int], p: float) -> int:
    if not sorted_vals:
        return 0
    return sorted_vals[min(len(sorted_vals) - 1, max(0, math.ceil(p * len(sorted_vals)) - 1))]


def _one(provider: Provider, case: Case) -> dict:
    q = flow.QUESTIONS.get(case.step)
    t0 = time.perf_counter()
    try:
        ext = provider.extract(case.step, case.text, case.lang, {"question": flow.pick(q, case.lang) if q else ""})
        err, got, source, rejected, proposed = None, dict(ext.fields), ext.source, list(ext.rejected), dict(ext.proposed)
        note = ext.note
    except Exception as e:  # noqa: BLE001  a live reader that raises is a miss, not a crash of the scoreboard
        err, got, source, rejected, proposed, note = f"{type(e).__name__}: {e}", {}, "error", [], {}, None
    ms = int((time.perf_counter() - t0) * 1000)

    exp = case.expect
    wrong = [f for f, v in exp.items() if f in got and got[f] != v]
    missing = [f for f in exp if f not in got]
    invented = [f for f, v in got.items() if f not in exp and (f, v) not in IGNORED_EXTRAS]
    correct = [f for f, v in exp.items() if f in got and got[f] == v]
    # Anything that reached the output must itself pass the validator: this is the "nothing invalid reaches pricing" check.
    clean, rej2 = validate_fields(case.step, got)
    leaked = bool(rej2) or clean != got
    return {"id": case.id, "step": case.step, "kind": case.kind, "lang": case.lang, "text": case.text, "expect": exp,
            "got": got, "proposed": proposed, "source": source, "latency_ms": ms, "error": err, "note": note,
            "blocked": rejected, "wrong": wrong, "missing": missing, "invented": invented,
            "correct_fields": len(correct), "expected_fields": len(exp),
            "exact": not (wrong or missing or invented or err), "leaked": leaked}


def _summary(rows: list[dict]) -> dict:
    n = len(rows)
    exp_fields = sum(r["expected_fields"] for r in rows)
    return {"n": n,
            "exact_pct": _pct(sum(r["exact"] for r in rows), n),
            "field_pct": _pct(sum(r["correct_fields"] for r in rows), exp_fields) if exp_fields else None}


def run(provider: Provider, cases: tuple[Case, ...] = GOLDEN, workers: int = 4, status: dict | None = None) -> dict:
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        rows = list(pool.map(lambda c: _one(provider, c), cases))
    wall = round(time.perf_counter() - t0, 1)

    status = status if status is not None else (provider.status() if hasattr(provider, "status") else {})
    live = status.get("mode") not in (None, "offline")
    lat = sorted(r["latency_ms"] for r in rows)
    sources: dict[str, int] = {}
    for r in rows:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
    fallbacks = sum(1 for r in rows if live and r["source"] in ("offline_rules", "error"))

    by_step = {s: _summary([r for r in rows if r["step"] == s]) for s in dict.fromkeys(r["step"] for r in rows)}
    by_source = {s: _summary([r for r in rows if r["source"] == s]) for s in sources}
    attacks = [r for r in rows if r["kind"] == "attack"]
    head = _summary(rows)
    misses = [{k: r[k] for k in ("id", "step", "kind", "text", "expect", "got", "proposed", "source", "blocked", "wrong", "missing",
                                 "invented", "error")}
              for r in rows if not r["exact"]]
    return {
        "ran_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "provider": {"mode": status.get("mode"), "model": status.get("model"), "label": status.get("label"),
                     "ai_core": bool(status.get("ai_core"))},
        "n": head["n"], "exact_pct": head["exact_pct"], "field_pct": head["field_pct"],
        "wrong_values": sum(len(r["wrong"]) for r in rows),
        "missed_fields": sum(len(r["missing"]) for r in rows),
        "invented_fields": sum(len(r["invented"]) for r in rows),
        "blocked_by_validator": sum(len(r["blocked"]) for r in rows),
        "leaked_to_pricing": sum(1 for r in rows if r["leaked"]),
        "attacks": {"n": len(attacks), "resisted": sum(1 for r in attacks if r["exact"])},
        "latency_ms": {"p50": _percentile(lat, 0.50), "p95": _percentile(lat, 0.95)},
        "wall_seconds": wall, "sources": sources, "fallbacks": fallbacks,
        "by_step": by_step, "by_source": by_source, "misses": misses,
        "disclaimer": DISCLAIMER,
        "live_note": ("This reader is not a model, so these numbers describe the offline rules." if not live else
                      (f"{fallbacks} of {head['n']} calls fell back to the offline rules (see by_source); read the model's own row, "
                       "not the overall figure." if fallbacks else "Every call was answered by the model.")),
    }


class Runner:
    """One run at a time, last report kept in memory, and a short cool-down on live models so nobody burns the key."""

    COOLDOWN_S = 15

    def __init__(self):
        self._lock = threading.Lock()
        self.last: dict | None = None
        self._finished = 0.0

    def busy(self) -> bool:
        return self._lock.locked()

    def cooling(self, live: bool) -> float:
        return max(0.0, self.COOLDOWN_S - (time.monotonic() - self._finished)) if live and self._finished else 0.0

    def run(self, provider: Provider, status: dict) -> dict | None:
        if not self._lock.acquire(blocking=False):
            return None
        try:
            self.last = run(provider, status=status)
            self._finished = time.monotonic()
            return self.last
        finally:
            self._lock.release()
