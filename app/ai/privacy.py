"""Pre-LLM PII redaction firewall (OWASP LLM06 / DPDP data minimization).

Masks common Indian personal identifiers BEFORE text leaves the process for an external LLM.
Deliberately avoids touching normal rupee amounts (e.g. 300000, 800000, 990000000).
"""
from __future__ import annotations

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    # PAN: 5 letters, 4 digits, 1 letter
    ("pan", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"), "[REDACTED_PAN]"),
    # IFSC: 4 letters, 0, 6 alphanumeric
    ("ifsc", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"), "[REDACTED_IFSC]"),
    # Labelled Aadhaar (with or without spaces/hyphens)
    ("aadhaar", re.compile(r"(?i)\b(?:aadhaar|aadhar|uid|आधार)\s*(?:no\.?|number|#|:|-)?\s*[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b"), "[REDACTED_AADHAAR]"),
    # Spaced or hyphenated 12-digit Aadhaar
    ("aadhaar", re.compile(r"\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b"), "[REDACTED_AADHAAR]"),
    # Labelled bank account numbers (9-18 digits)
    ("account", re.compile(r"(?i)\b(?:a/c|acct|account|khata|खाता)\s*(?:no\.?|number|#|:|-)?\s*\d{9,18}\b"), "[REDACTED_ACCOUNT]"),
    # UPI IDs or email addresses
    ("upi_or_email", re.compile(r"\b[A-Za-z0-9._-]{2,}@[A-Za-z]{2,}(?:\.[A-Za-z]{2,})?\b"), "[REDACTED_ID]"),
    # 10-digit Indian mobile numbers (optional +91 or leading 0)
    ("phone", re.compile(r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{9}(?!\d)"), "[REDACTED_PHONE]"),
)


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Return (sanitized_text, counts_by_kind). Never raises on empty or non-string input."""
    if not text:
        return "", {}
    out = str(text)
    counts: dict[str, int] = {}
    for kind, pat, repl in _PATTERNS:
        out, n = pat.subn(repl, out)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    return out, counts
