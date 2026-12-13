"""BCP 47 subset: language[-Script][-REGION][-variant...].

Extensions (-u-, -t-, -x-) and grandfathered tags are rejected on purpose:
they do not change label selection in the MVP and accepting them silently
would make fallback non-obvious.
"""

from __future__ import annotations

import re

from .errors import TerminologyError

_LOCALE_RE = re.compile(
    r"^(?P<lang>[A-Za-z]{2,3})"
    r"(?:-(?P<script>[A-Za-z]{4}))?"
    r"(?:-(?P<region>[A-Za-z]{2}|[0-9]{3}))?"
    r"(?P<variants>(?:-(?:[A-Za-z0-9]{5,8}|[0-9][A-Za-z0-9]{3}))*)$"
)

_RTL_LANGS = {"ar", "he", "fa", "ur", "ps", "yi", "dv", "ckb", "sd", "ug"}
_RTL_SCRIPTS = {"Arab", "Hebr", "Thaa", "Syrc", "Nkoo", "Adlm", "Rohg"}
_LTR_SCRIPTS_OVERRIDE = {"Latn", "Cyrl"}


def canonicalize(tag: object) -> str:
    if not isinstance(tag, str) or len(tag) > 35:
        raise TerminologyError("invalid_locale", f"invalid locale: {tag!r}")
    m = _LOCALE_RE.match(tag)
    if not m:
        raise TerminologyError("invalid_locale", f"invalid locale: {tag!r}")
    parts = [m.group("lang").lower()]
    if m.group("script"):
        parts.append(m.group("script").title())
    if m.group("region"):
        parts.append(m.group("region").upper())
    variants = m.group("variants")
    if variants:
        parts.extend(v.lower() for v in variants.strip("-").split("-"))
    return "-".join(parts)


def is_valid(tag: object) -> bool:
    try:
        canonicalize(tag)
        return True
    except TerminologyError:
        return False


def chain(tag: str) -> list[str]:
    """Truncation fallback: zh-Hant-TW -> zh-Hant-TW, zh-Hant, zh."""
    parts = canonicalize(tag).split("-")
    return ["-".join(parts[:i]) for i in range(len(parts), 0, -1)]


def language(tag: str) -> str:
    return canonicalize(tag).split("-")[0]


def direction(tag: str) -> str:
    m = _LOCALE_RE.match(canonicalize(tag))
    script = m.group("script")
    if script:
        if script in _RTL_SCRIPTS:
            return "rtl"
        if script in _LTR_SCRIPTS_OVERRIDE:
            return "ltr"
    return "rtl" if m.group("lang") in _RTL_LANGS else "ltr"


PLURAL_CATEGORIES = ("zero", "one", "two", "few", "many", "other")


def plural_category(tag: str, count: int) -> str:
    """Cardinal category for non-negative integers (CLDR subset).

    Languages not listed fall to "other"; the form chain then still reaches
    plural.other and default, so the result stays deterministic.
    """
    lang = language(tag)
    n = count
    if lang in {"ja", "zh", "ko", "th", "vi", "id", "ms", "my", "lo", "km"}:
        return "other"
    if lang in {"en", "de", "nl", "sv", "da", "nb", "nn", "no", "fi", "et", "it", "es", "el", "hu", "tr"}:
        return "one" if n == 1 else "other"
    if lang in {"fr", "hy", "kab"}:
        return "one" if n in (0, 1) else "other"
    if lang == "ar":
        if n == 0:
            return "zero"
        if n == 1:
            return "one"
        if n == 2:
            return "two"
        if 3 <= n % 100 <= 10:
            return "few"
        if 11 <= n % 100 <= 99:
            return "many"
        return "other"
    if lang == "he":
        if n == 1:
            return "one"
        if n == 2:
            return "two"
        return "other"
    return "other"
