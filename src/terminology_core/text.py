"""Label text rules and output-safety helpers.

Labels are plain text data. They are never interpreted as markup, templates
(other than the documented {placeholder} grammar of message labels) or code.
"""

from __future__ import annotations

import html
import re
import unicodedata

# Zero-width (non-)joiners are required for correct spelling in several
# scripts (Persian, Indic); every other format character, including bidi
# embeddings/overrides/isolates, is rejected. Direction isolation is added
# at render time by the consumer, never stored in a label.
_ALLOWED_FORMAT_CHARS = {"‌", "‍"}
_FORBIDDEN_CATEGORIES = {"Cc", "Co", "Cs", "Cn", "Zl", "Zp"}

MAX_LENGTH = {
    ("noun", "default"): 64,
    ("noun", "short"): 24,
    ("noun", "plural"): 64,
    ("action", "default"): 40,
    ("action", "short"): 24,
    ("message", "default"): 400,
    ("message", "plural"): 400,
}
DEFINITION_MAX = 1000
ALIAS_MAX = 64
QUERY_MAX = 100
PARAM_MAX = 200

PLACEHOLDER_RE = re.compile(r"\{([a-z][a-z0-9_]{0,31})\}")


def forbidden_characters(value: str) -> list[str]:
    bad = []
    for ch in value:
        cat = unicodedata.category(ch)
        if cat in _FORBIDDEN_CATEGORIES or (cat == "Cf" and ch not in _ALLOWED_FORMAT_CHARS):
            bad.append(f"U+{ord(ch):04X}")
    return bad


def check_text(value: object, max_len: int) -> list[str]:
    """Return violated rule codes; empty list means the text is acceptable."""
    if not isinstance(value, str):
        return ["not_string"]
    problems = []
    if value.strip() == "":
        return ["empty"]
    if value != value.strip():
        problems.append("surrounding_whitespace")
    if not unicodedata.is_normalized("NFC", value):
        problems.append("not_nfc")
    if len(value) > max_len:
        problems.append("too_long")
    if forbidden_characters(value):
        problems.append("forbidden_character")
    return problems


def template_placeholders(template: str) -> list[str] | None:
    """Placeholder names in order, or None if stray braces exist."""
    names = PLACEHOLDER_RE.findall(template)
    if "{" in PLACEHOLDER_RE.sub("", template) or "}" in PLACEHOLDER_RE.sub("", template):
        return None
    return names


def normalize_for_search(value: str) -> str:
    folded = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(folded.split())


def html_escape(value: str) -> str:
    return html.escape(value, quote=True)


_STRONG_RTL = {"R", "AL"}

FSI = "⁨"
PDI = "⁩"


def contains_rtl(value: str) -> bool:
    return any(unicodedata.bidirectional(ch) in _STRONG_RTL for ch in value)
