"""Output helpers for consumers. Labels are always treated as plain text."""

from __future__ import annotations

from . import text


def html_text(result: dict) -> str:
    """Escaped label wrapped in <bdi> with dir/lang, safe for HTML text nodes."""
    if result.get("status") != "resolved":
        return f'<span class="term-missing">{text.html_escape(result.get("display_fallback") or "")}</span>'
    return (f'<bdi lang="{text.html_escape(result["locale"])}" dir="{result["direction"]}">'
            f'{text.html_escape(result["text"])}</bdi>')


def html_message(result: dict) -> str:
    """Escaped message; each parameter is isolated so user data cannot reorder text."""
    if result.get("status") != "resolved":
        return html_text(result)
    out = []
    for part in result["parts"]:
        escaped = text.html_escape(part["text"])
        out.append(f"<bdi>{escaped}</bdi>" if part["type"] == "param" else escaped)
    return f'<span lang="{text.html_escape(result["locale"])}" dir="{result["direction"]}">{"".join(out)}</span>'


def plain_message(result: dict) -> str:
    """Plain-text message (email/notification). Params containing RTL text are
    wrapped in FSI..PDI so they cannot visually reorder the surrounding sentence."""
    if result.get("status") != "resolved":
        return result.get("display_fallback") or ""
    out = []
    for part in result["parts"]:
        if part["type"] == "param" and text.contains_rtl(part["text"]):
            out.append(text.FSI + part["text"] + text.PDI)
        else:
            out.append(part["text"])
    return "".join(out)
