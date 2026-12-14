"""Immutable data model: Concept, Label, Alias, Pack."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

FORMAT = "terminology-core.dictionary/1"

KEY_RE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
KEY_MAX = 128
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")
PACK_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,99}$")
TENANT_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
CONTEXT_RE = re.compile(r"^[a-z][a-z0-9_.:-]{0,63}$")
VERSION_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
PARAM_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")

LAYERS = ("concepts", "standard", "tenant")
KINDS = ("entity", "role", "state", "action", "message")
STATUSES = ("active", "deprecated", "retired")
USES = ("noun", "action", "message")
LABEL_FORMS = (
    "default",
    "short",
    "plural.zero",
    "plural.one",
    "plural.two",
    "plural.few",
    "plural.many",
    "plural.other",
)
REQUEST_FORMS = ("default", "short", "plural")

# Which display unit a concept kind may be shown as. An action is never
# displayed by composing its noun with a verb, so "noun" is not allowed
# for actions and vice versa.
USES_BY_KIND = {
    "entity": ("noun",),
    "role": ("noun",),
    "state": ("noun",),
    "action": ("action",),
    "message": ("message",),
}


def parse_version(v: str) -> tuple[int, int, int]:
    m = VERSION_RE.match(v)
    if not m:
        raise ValueError(v)
    return tuple(int(x) for x in m.groups())  # type: ignore[return-value]


@dataclass(frozen=True)
class Concept:
    key: str
    id: str
    kind: str
    definition: dict
    status: str = "active"
    replaced_by: str | None = None
    params: tuple = ()
    pack: str = ""
    version: str = ""

    def to_ref(self) -> dict:
        return {"key": self.key, "id": self.id, "kind": self.kind, "status": self.status}


@dataclass(frozen=True)
class Label:
    concept: str
    locale: str
    use: str
    form: str
    context: str | None
    value: str
    pack: str
    version: str
    layer: str
    tenant: str | None
    path: str = ""


@dataclass(frozen=True)
class Alias:
    concept: str
    locale: str
    value: str
    context: str | None
    pack: str
    version: str
    layer: str
    tenant: str | None
    path: str = ""


@dataclass
class Pack:
    pack: str
    version: str
    layer: str
    tenant: str | None
    namespaces: tuple
    concepts: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    aliases: list = field(default_factory=list)
    content_hash: str = ""
    source: str = ""

    @property
    def ref(self) -> str:
        return f"{self.pack}@{self.version}"
