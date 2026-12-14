"""Error and diagnostic types shared by every module."""

from __future__ import annotations

from dataclasses import dataclass, field


class TerminologyError(Exception):
    """A request or dictionary that the contract refuses.

    `code` is part of the public contract (see docs/contracts/terminology-core-public-contract-spec.md);
    the message is for humans only.
    """

    def __init__(self, code: str, message: str = "", *, detail: dict | None = None):
        super().__init__(message or code)
        self.code = code
        self.detail = detail or {}

    def to_dict(self) -> dict:
        out = {"error": self.code, "message": str(self)}
        if self.detail:
            out["detail"] = self.detail
        return out


@dataclass(frozen=True)
class Diagnostic:
    severity: str  # "error" | "warning"
    code: str
    message: str
    pack: str | None = None
    path: str | None = None  # file path or JSON pointer-ish location
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        out = {"severity": self.severity, "code": self.code, "message": self.message}
        if self.pack:
            out["pack"] = self.pack
        if self.path:
            out["path"] = self.path
        if self.extra:
            out.update(self.extra)
        return out


class DictionaryError(TerminologyError):
    def __init__(self, diagnostics: list[Diagnostic]):
        errors = [d for d in diagnostics if d.severity == "error"]
        super().__init__(
            "invalid_dictionary",
            f"{len(errors)} dictionary error(s): "
            + "; ".join(f"{d.code} ({d.path or d.pack})" for d in errors[:5]),
        )
        self.diagnostics = diagnostics
