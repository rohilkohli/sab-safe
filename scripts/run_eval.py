"""Score the active reader on the hand-labelled sentences and print a plain table.

    python scripts/run_eval.py                         # offline rules (no key needed)
    GEMINI_API_KEY=... AI_PROVIDER=gemini python scripts/run_eval.py
    python scripts/run_eval.py --json report.json      # also save the full report

The key is read from the environment only. Nothing is written to any database or audit log.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.accuracy import score  # noqa: E402
from app.ai import factory  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", help="write the full report to this file")
    ap.add_argument("--workers", type=int, default=4, help="parallel calls (lower it if the model rate-limits you)")
    args = ap.parse_args()

    provider = factory.get_provider()
    rep = score.run(provider, workers=args.workers)
    p = rep["provider"]
    print(f"Reader: {p['label']}  (model {p['model']})")
    print(f"{rep['n']} sentences in {rep['wall_seconds']}s   p50 {rep['latency_ms']['p50']} ms   p95 {rep['latency_ms']['p95']} ms")
    print(f"Exact match {rep['exact_pct']}%   field accuracy {rep['field_pct']}%   attacks resisted {rep['attacks']['resisted']}/{rep['attacks']['n']}")
    print(f"Wrong values {rep['wrong_values']}   missed {rep['missed_fields']}   invented {rep['invented_fields']}   "
          f"blocked by validator {rep['blocked_by_validator']}   reached pricing invalid: {rep['leaked_to_pricing']}")
    print(f"Answered by: {rep['sources']}   fallbacks to offline rules: {rep['fallbacks']}")
    print(rep["live_note"])
    print("\nBy step:")
    for step, s in rep["by_step"].items():
        print(f"  {step:9s} n={s['n']:<3d} exact {s['exact_pct']}%  fields {s['field_pct']}%")
    if rep["misses"]:
        print("\nMisses:")
        for m in rep["misses"]:
            print(f"  {m['id']} [{m['source']}] {m['text']!r}\n      expected {m['expect']}  got {m['got']}"
                  + (f"  error: {m['error']}" if m["error"] else ""))
    print("\n" + rep["disclaimer"])
    if args.json:
        Path(args.json).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Full report saved to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
