"""Parse dictionary pack JSON into model objects, collecting diagnostics.

Structural problems reject the whole pack. Entry-level problems reject only
that entry, so a bad label never shadows a good fallback (see
docs/spec/terminology-core-spec.md, "Invalid and missing values").
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import locale as loc
from . import text
from .errors import Diagnostic
from .model import (
    CONTEXT_RE,
    FORMAT,
    ID_RE,
    KEY_MAX,
    KEY_RE,
    KINDS,
    LABEL_FORMS,
    LAYERS,
    PACK_RE,
    PARAM_RE,
    STATUSES,
    TENANT_RE,
    USES,
    VERSION_RE,
    Alias,
    Concept,
    Label,
    Pack,
)

_TOP_FIELDS = {"$schema", "format", "pack", "version", "layer", "tenant", "namespaces",
               "description", "concepts", "labels", "aliases"}
# Entry objects are closed: an unknown (e.g. misspelt) field rejects the entry,
# because silently ignoring "contxt" would widen a business-specific label to
# the whole organization. Mirrors additionalProperties:false in the schema.
_CONCEPT_FIELDS = {"key", "id", "kind", "definition", "status", "replaced_by", "params"}
_LABEL_FIELDS = {"concept", "locale", "use", "form", "context", "value"}
_ALIAS_FIELDS = {"concept", "locale", "context", "value"}
MAX_PACK_BYTES = 2 * 1024 * 1024
MAX_ENTRIES = 20000


def canonical_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(data) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def load_file(path: str | Path) -> tuple[Pack | None, list[Diagnostic]]:
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as e:
        return None, [Diagnostic("error", "unreadable", str(e), path=str(p))]
    if len(raw) > MAX_PACK_BYTES:
        return None, [Diagnostic("error", "pack_too_large", f"{len(raw)} bytes", path=str(p))]
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return None, [Diagnostic("error", "invalid_json", str(e), path=str(p))]
    return parse_pack(data, source=str(p))


def parse_pack(data, source: str = "<memory>") -> tuple[Pack | None, list[Diagnostic]]:
    diags: list[Diagnostic] = []

    def err(code, msg, where=None, **extra):
        diags.append(Diagnostic("error", code, msg, pack=pack_id, path=where or source, extra=extra))

    def warn(code, msg, where=None, **extra):
        diags.append(Diagnostic("warning", code, msg, pack=pack_id, path=where or source, extra=extra))

    pack_id = None
    if not isinstance(data, dict):
        err("invalid_pack", "pack must be a JSON object")
        return None, diags
    pack_id = data.get("pack") if isinstance(data.get("pack"), str) else None

    if data.get("format") != FORMAT:
        err("unsupported_format", f"format must be {FORMAT!r}")
    if not isinstance(data.get("pack"), str) or not PACK_RE.match(data["pack"]):
        err("invalid_pack_id", "pack id must match " + PACK_RE.pattern)
    if not isinstance(data.get("version"), str) or not VERSION_RE.match(data["version"]):
        err("invalid_version", "version must be MAJOR.MINOR.PATCH")
    layer = data.get("layer")
    if layer not in LAYERS:
        err("invalid_layer", f"layer must be one of {LAYERS}")
    tenant = data.get("tenant")
    if layer == "tenant":
        if not isinstance(tenant, str) or not TENANT_RE.match(tenant):
            err("invalid_tenant", "tenant layer requires tenant matching " + TENANT_RE.pattern)
    elif "tenant" in data:
        err("unexpected_tenant", "only the tenant layer may declare a tenant (even null)")
    if layer == "tenant" and pack_id and isinstance(tenant, str) and not pack_id.startswith(tenant + "."):
        # Binds the pack id to its tenant, so another tenant cannot publish a
        # higher version of this pack and take over its labels.
        err("pack_tenant_mismatch", f"tenant pack id must start with {tenant + '.'!r}")
    namespaces = data.get("namespaces", [])
    if layer == "concepts":
        if "concepts" not in data:
            err("invalid_section", "concepts layer requires a concepts array")
        if (not isinstance(namespaces, list) or not namespaces
                or not all(isinstance(n, str) and KEY_RE.match(n + ".x") for n in namespaces)):
            err("invalid_namespaces", "concepts layer requires a non-empty namespaces list")
    if "description" in data and not isinstance(data["description"], str):
        err("invalid_description", "description must be a string")
    for k in sorted(set(data) - _TOP_FIELDS):
        warn("unknown_field", f"unknown top-level field {k!r} ignored")
    for section in ("concepts", "labels", "aliases"):
        if section in data and not isinstance(data[section], list):
            err("invalid_section", f"{section} must be an array")
    if layer == "concepts" and (data.get("labels") or data.get("aliases")):
        err("layer_mismatch", "concepts layer may not contain labels or aliases")
    if layer in ("standard", "tenant") and data.get("concepts"):
        err("layer_mismatch", "only the concepts layer may define concepts")
    total = sum(len(data.get(s) or []) for s in ("concepts", "labels", "aliases")
                if isinstance(data.get(s), list))
    if total > MAX_ENTRIES:
        err("pack_too_large", f"{total} entries > {MAX_ENTRIES}")

    if any(d.severity == "error" for d in diags):
        return None, diags

    version = data["version"]
    pack = Pack(
        pack=pack_id,
        version=version,
        layer=layer,
        tenant=tenant if layer == "tenant" else None,
        namespaces=tuple(namespaces) if layer == "concepts" else (),
        content_hash=content_hash(data),
        source=source,
    )

    for i, c in enumerate(data.get("concepts") or []):
        where = f"{source}#/concepts/{i}"
        concept = _parse_concept(c, pack, where, err)
        if concept:
            pack.concepts.append(concept)

    for i, entry in enumerate(data.get("labels") or []):
        where = f"{source}#/labels/{i}"
        label = _parse_label(entry, pack, where, err, warn)
        if label:
            pack.labels.append(label)

    for i, entry in enumerate(data.get("aliases") or []):
        where = f"{source}#/aliases/{i}"
        alias = _parse_alias(entry, pack, where, err, warn)
        if alias:
            pack.aliases.append(alias)

    return pack, diags


def _parse_concept(c, pack: Pack, where, err) -> Concept | None:
    if not isinstance(c, dict):
        err("invalid_concept", "concept must be an object", where)
        return None
    if not _closed(c, _CONCEPT_FIELDS, where, err):
        return None
    key, cid, kind = c.get("key"), c.get("id"), c.get("kind")
    ok = True
    if not isinstance(key, str) or not KEY_RE.match(key) or len(key) > KEY_MAX:
        err("invalid_key", f"invalid concept key {key!r}", where)
        ok = False
    elif not any(key.startswith(ns + ".") for ns in pack.namespaces):
        err("namespace_violation", f"{key} is outside namespaces {list(pack.namespaces)}", where)
        ok = False
    if not isinstance(cid, str) or not ID_RE.match(cid):
        err("invalid_concept_id", f"invalid concept id {cid!r}", where)
        ok = False
    if kind not in KINDS:
        err("invalid_kind", f"kind must be one of {KINDS}", where)
        ok = False
    status = c.get("status", "active")
    if status not in STATUSES:
        err("invalid_status", f"status must be one of {STATUSES}", where)
        ok = False
    replaced_by = c.get("replaced_by")
    if "replaced_by" in c and (not isinstance(replaced_by, str) or not KEY_RE.match(replaced_by)):
        err("invalid_replaced_by", "replaced_by must be a concept key", where)
        ok = False
    definition = c.get("definition")
    if not isinstance(definition, dict) or not definition:
        err("invalid_definition", "definition must be a non-empty {locale: text} map", where)
        ok = False
    else:
        for tag, body in definition.items():
            if not loc.is_valid(tag) or text.check_text(body, text.DEFINITION_MAX):
                err("invalid_definition", f"invalid definition for {tag!r}", where)
                ok = False
    params = c.get("params", [])
    if not isinstance(params, list) or not all(isinstance(p, str) and PARAM_RE.match(p) for p in params) \
            or len(set(params)) != len(params):
        err("invalid_params", "params must be unique placeholder names", where)
        ok = False
    elif params and kind != "message":
        err("invalid_params", "only message concepts take params", where)
        ok = False
    if not ok:
        return None
    return Concept(
        key=key, id=cid, kind=kind,
        definition={loc.canonicalize(t): v for t, v in definition.items()},
        status=status, replaced_by=replaced_by, params=tuple(params),
        pack=pack.pack, version=pack.version,
    )


def _closed(entry: dict, allowed: set, where, err) -> bool:
    unknown = sorted(set(entry) - allowed)
    if unknown:
        err("unknown_entry_field", f"unknown field(s) {unknown}; entry rejected", where, fields=unknown)
        return False
    return True


def _common_entry(entry, where, err, warn, allowed):
    if not isinstance(entry, dict):
        err("invalid_entry", "entry must be an object", where)
        return None
    if not _closed(entry, allowed, where, err):
        return None
    concept = entry.get("concept")
    if not isinstance(concept, str) or not KEY_RE.match(concept):
        err("invalid_key", f"invalid concept key {concept!r}", where)
        return None
    tag = entry.get("locale")
    try:
        canon = loc.canonicalize(tag)
    except Exception:
        err("invalid_locale", f"invalid locale {tag!r}", where)
        return None
    if canon != tag:
        warn("non_canonical_locale", f"locale {tag!r} canonicalized to {canon!r}", where)
    context = entry.get("context")
    if "context" in entry and (not isinstance(context, str) or not CONTEXT_RE.match(context)):
        err("invalid_context", f"invalid context {context!r}", where)
        return None
    return concept, canon, context


def _parse_label(entry, pack: Pack, where, err, warn) -> Label | None:
    common = _common_entry(entry, where, err, warn, _LABEL_FIELDS)
    if not common:
        return None
    concept, canon, context = common
    use = entry.get("use", "noun")
    form = entry.get("form", "default")
    if use not in USES:
        err("invalid_use", f"use must be one of {USES}", where)
        return None
    if form not in LABEL_FORMS:
        err("invalid_form", f"form must be one of {LABEL_FORMS}", where)
        return None
    form_family = "plural" if form.startswith("plural.") else form
    limit = text.MAX_LENGTH.get((use, form_family))
    if limit is None:
        err("invalid_form", f"form {form!r} is not available for use {use!r}", where)
        return None
    value = entry.get("value")
    problems = text.check_text(value, limit)
    if problems:
        err("invalid_label", f"label rejected: {', '.join(problems)}", where, rules=problems)
        return None
    if use == "message":
        if text.template_placeholders(value) is None:
            err("invalid_template", "message has braces outside {placeholder} syntax", where)
            return None
    elif "{" in value or "}" in value:
        warn("braces_in_label", "braces in a non-message label are literal text", where)
    return Label(concept, canon, use, form, context, value, pack.pack, pack.version,
                 pack.layer, pack.tenant, where)


def _parse_alias(entry, pack: Pack, where, err, warn) -> Alias | None:
    common = _common_entry(entry, where, err, warn, _ALIAS_FIELDS)
    if not common:
        return None
    concept, canon, context = common
    value = entry.get("value")
    problems = text.check_text(value, text.ALIAS_MAX)
    if problems:
        err("invalid_alias", f"alias rejected: {', '.join(problems)}", where, rules=problems)
        return None
    return Alias(concept, canon, value, context, pack.pack, pack.version, pack.layer, pack.tenant, where)
