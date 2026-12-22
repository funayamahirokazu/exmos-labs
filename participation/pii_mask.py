#!/usr/bin/env python3
"""Mask personal information before sending text to external AI services.

Conservative pattern-based masking (privacy policy v1.1): email addresses,
phone numbers, credit-card-like digit sequences, My Number-like 12-digit
sequences, and postal codes with the 〒 prefix are replaced with bracketed
labels. This is a safety net, not a guarantee; users are still told not to
post personal or confidential information.
"""
import re

# Order matters: longer/more specific patterns first so a card number is
# not partially consumed as a phone or My Number sequence.
_PATTERNS = [
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"),
     "[メールアドレス]"),
    # 13-19 digits, optionally separated by single spaces or hyphens.
    ("credit_card", re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)"),
     "[クレジットカード番号様の数字列]"),
    # Japanese phone numbers: +81 form, hyphenated, or mobile contiguous.
    ("phone", re.compile(
        r"(?<!\d)(?:\+81[ \-]?[1-9]\d{0,3}[ \-]?\d{1,4}[ \-]?\d{3,4}"
        r"|0\d{1,4}[ \-]\d{1,4}[ \-]\d{3,4}"
        r"|0[789]0\d{8})(?!\d)"),
     "[電話番号]"),
    # My Number-like: 12 digits, optionally grouped 4-4-4.
    ("my_number", re.compile(r"(?<!\d)\d{4}[ \-]?\d{4}[ \-]?\d{4}(?!\d)"),
     "[マイナンバー様の12桁数字]"),
    ("postal_code", re.compile(r"〒\s?\d{3}-\d{4}"), "[郵便番号]"),
]


def mask_pii_detail(text):
    """Return (masked_text, {kind: count}) for non-zero kinds."""
    counts = {}
    masked = text or ""
    for kind, pattern, label in _PATTERNS:
        def _sub(m, kind=kind, label=label):
            if kind == "credit_card":
                digits = re.sub(r"\D", "", m.group(0))
                if not 13 <= len(digits) <= 19:
                    return m.group(0)
            counts[kind] = counts.get(kind, 0) + 1
            return label
        masked = pattern.sub(_sub, masked)
    return masked, counts


def mask_pii(text):
    """Return (masked_text, total_replacements)."""
    masked, counts = mask_pii_detail(text)
    return masked, sum(counts.values())
