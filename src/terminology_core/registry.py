"""Registry: an immutable snapshot of selected packs, plus the resolver.

The precedence order and fallback path are specified in
docs/spec/terminology-core-spec.md ("Resolution"). Keep the two in sync.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from . import locale as loc
from . import text
from .errors import DictionaryError, Diagnostic, TerminologyError
from .loader import canonical_json, content_hash, load_file
from .model import (
    CONTEXT_RE,
    ID_RE,
    KEY_RE,
    REQUEST_FORMS,
    TENANT_RE,
    USES,
    USES_BY_KIND,
    Concept,
    Pack,
    parse_version,
)

MAX_CONTEXTS = 8
SEARCH_LIMIT_MAX = 50
_CONFLICT = object()


class Registry:
    def __init__(self, packs: list[Pack], *, pins: dict | None = None,
                 default_locale: str = "en", diagnostics: list[Diagnostic] | None = None):
        self.default_locale = loc.canonicalize(default_locale)
        self.diagnostics: list[Diagnostic] = list(diagnostics or [])
        self.packs = self._select_versions(packs, pins or {})
        self.available = sorted({p.ref for p in packs})
        self.concepts: dict[str, Concept] = {}
        self.concepts_by_id: dict[str, Concept] = {}
        # (tenant|None, context|None, locale, concept, use, form) -> Label | _CONFLICT
        self._labels: dict[tuple, object] = {}
        self._conflicts: dict[tuple, list] = {}
        self._aliases = []
        self._search_entries = []
        self._build()
        self.snapshot = content_hash(
            {"default_locale": self.default_locale,
             "packs": sorted([p.pack, p.version, p.content_hash] for p in self.packs)}
        )

    # ------------------------------------------------------------------ load
    @classmethod
    def load(cls, paths, *, pins: dict | None = None, default_locale: str = "en",
             strict: bool = False) -> "Registry":
        files: list[Path] = []
        for p in paths:
            p = Path(p)
            files.extend(sorted(p.rglob("*.json")) if p.is_dir() else [p])
        packs, diags = [], []
        for f in files:
            pack, d = load_file(f)
            diags.extend(d)
            if pack:
                packs.append(pack)
        reg = cls(packs, pins=pins, default_locale=default_locale, diagnostics=diags)
        if strict and reg.errors():
            raise DictionaryError(reg.diagnostics)
        return reg

    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    def _diag(self, severity, code, msg, **kw):
        self.diagnostics.append(Diagnostic(severity, code, msg, **kw))

    def _select_versions(self, packs: list[Pack], pins: dict) -> list[Pack]:
        by_id: dict[str, list[Pack]] = defaultdict(list)
        for p in packs:
            by_id[p.pack].append(p)
        chosen = []
        for pid in sorted(by_id):
            versions = by_id[pid]
            if len({(p.layer, p.tenant) for p in versions}) > 1:
                # Fail closed: a pack id belongs to exactly one layer/tenant.
                # Picking the highest version would let one tenant take over
                # another tenant's pack.
                self._diag("error", "pack_identity_changed",
                           f"versions of {pid} disagree on layer/tenant; using none of them",
                           pack=pid, path=", ".join(sorted(x.source for x in versions)))
                if pid in pins:
                    raise TerminologyError("unknown_pin", f"{pid} was rejected (pack_identity_changed)",
                                           detail={"pack": pid, "version": pins[pid]})
                continue
            seen = defaultdict(list)
            for p in versions:
                seen[p.version].append(p)
            versions = []
            for v, same in seen.items():
                if len({x.content_hash for x in same}) > 1:
                    self._diag("error", "duplicate_pack_version",
                               f"{pid}@{v} has {len(same)} different contents; using none of them",
                               pack=pid, path=", ".join(x.source for x in same))
                    continue
                if len(same) > 1:
                    self._diag("warning", "same_pack_loaded_twice", f"{pid}@{v} loaded {len(same)} times",
                               pack=pid, path=", ".join(x.source for x in same))
                versions.append(same[0])
            if not versions:
                continue
            if pid in pins:
                match = [p for p in versions if p.version == pins[pid]]
                if not match:
                    raise TerminologyError("unknown_pin", f"no {pid}@{pins[pid]} loaded",
                                           detail={"pack": pid, "version": pins[pid]})
                chosen.append(match[0])
            else:
                chosen.append(max(versions, key=lambda p: parse_version(p.version)))
        for pid in pins:
            if pid not in by_id:
                raise TerminologyError("unknown_pin", f"no pack {pid} loaded", detail={"pack": pid})
        return chosen

    def _build(self) -> None:
        for p in self.packs:
            for c in p.concepts:
                if c.key in self.concepts:
                    self._diag("error", "duplicate_concept_key", f"{c.key} defined twice",
                               pack=p.pack, extra={"concept": c.key})
                    continue
                if c.id in self.concepts_by_id:
                    self._diag("error", "duplicate_concept_id",
                               f"id {c.id} used by {self.concepts_by_id[c.id].key} and {c.key}",
                               pack=p.pack, extra={"concept": c.key})
                    continue
                self.concepts[c.key] = c
                self.concepts_by_id[c.id] = c
        for c in list(self.concepts.values()):
            if c.replaced_by and c.replaced_by not in self.concepts:
                self._diag("error", "unknown_replacement",
                           f"{c.key} replaced_by unknown {c.replaced_by}", pack=c.pack)

        slots: dict[tuple, list] = defaultdict(list)
        for p in self.packs:
            for lb in p.labels:
                c = self.concepts.get(lb.concept)
                if c is None:
                    self._diag("error", "unknown_concept", f"label for undefined {lb.concept}",
                               pack=p.pack, path=lb.path)
                    continue
                if lb.use not in USES_BY_KIND[c.kind]:
                    self._diag("error", "use_not_allowed",
                               f"{c.kind} {c.key} cannot have use {lb.use!r}",
                               pack=p.pack, path=lb.path)
                    continue
                if lb.use == "message":
                    names = text.template_placeholders(lb.value) or []
                    unknown = sorted(set(names) - set(c.params))
                    if unknown:
                        self._diag("error", "unknown_placeholder",
                                   f"{c.key} has no params {unknown}", pack=p.pack, path=lb.path)
                        continue
                slots[(lb.tenant, lb.context, lb.locale, lb.concept, lb.use, lb.form)].append(lb)
            for al in p.aliases:
                if al.concept not in self.concepts:
                    self._diag("error", "unknown_concept", f"alias for undefined {al.concept}",
                               pack=p.pack, path=al.path)
                    continue
                self._aliases.append(al)

        for slot, entries in slots.items():
            values = sorted({e.value for e in entries})
            if len(values) > 1:
                self._labels[slot] = _CONFLICT
                self._conflicts[slot] = entries
                self._diag("error", "label_conflict",
                           f"{len(values)} different values at the same precedence for {slot[3]}",
                           pack=",".join(sorted({e.pack for e in entries})),
                           path=", ".join(e.path for e in entries),
                           extra={"slot": _slot_dict(slot), "values": values})
            else:
                if len(entries) > 1:
                    self._diag("warning", "duplicate_label", f"same label defined {len(entries)} times",
                               path=", ".join(e.path for e in entries))
                self._labels[slot] = sorted(entries, key=lambda e: (e.pack, e.path))[0]
                if slot[4] != "message":  # message templates are sentences, not search terms
                    self._search_entries.append(self._labels[slot])

        # The default-locale fallback consults only the standard layer, so a
        # concept without a general standard label in the default locale shows
        # as `missing` to readers of other languages.
        default_tags = loc.chain(self.default_locale)
        for c in self.concepts.values():
            if c.status == "retired":
                continue
            for use in USES_BY_KIND[c.kind]:
                hits = [self._labels.get((None, None, t, c.key, use, f))
                        for t in default_tags for f in ("default", "plural.other")]
                if not any(h is not None and h is not _CONFLICT for h in hits):
                    self._diag("warning", "no_standard_default_label",
                               f"{c.key} ({use}) has no standard {self.default_locale} label; "
                               "readers of other locales will get status missing",
                               pack=c.pack, extra={"concept": c.key, "use": use})

    # ----------------------------------------------------------- validation
    def _concept(self, ref: str) -> Concept | None:
        if not isinstance(ref, str):
            raise TerminologyError("invalid_request", "concept must be a string")
        if KEY_RE.match(ref):
            return self.concepts.get(ref)
        if ID_RE.match(ref):
            return self.concepts_by_id.get(ref)
        raise TerminologyError("invalid_request", f"invalid concept reference {ref!r}")

    @staticmethod
    def _check_tenant(tenant):
        if tenant is not None and (not isinstance(tenant, str) or not TENANT_RE.match(tenant)):
            raise TerminologyError("invalid_request", f"invalid tenant {tenant!r}")

    @staticmethod
    def _check_contexts(contexts) -> tuple:
        if contexts is None:
            return ()
        if isinstance(contexts, str):
            contexts = [contexts]
        if not isinstance(contexts, (list, tuple)) or len(contexts) > MAX_CONTEXTS:
            raise TerminologyError("invalid_request", f"contexts must be a list of <= {MAX_CONTEXTS}")
        for c in contexts:
            if not isinstance(c, str) or not CONTEXT_RE.match(c):
                raise TerminologyError("invalid_request", f"invalid context {c!r}")
        return tuple(dict.fromkeys(contexts))

    def _locale_chains(self, requested: str) -> tuple[list[str], list[str]]:
        """(requested truncation chain, default-locale tags not already in it)."""
        try:
            primary = loc.chain(requested)
        except TerminologyError as e:
            raise TerminologyError("invalid_request", str(e)) from None
        return primary, [t for t in loc.chain(self.default_locale) if t not in primary]

    @staticmethod
    def _scope_chain(tenant, contexts, *, standard_only: bool = False) -> list[tuple]:
        scopes = []
        if tenant and not standard_only:
            scopes += [(tenant, c) for c in contexts] + [(tenant, None)]
        scopes += [(None, c) for c in contexts] + [(None, None)]
        return scopes

    def lookup_path(self, tenant, locale_tag, contexts) -> list[tuple]:
        """The ordered (phase, scope_tenant, context, locale) path; forms are tried inside each step.

        Phase "requested": scope outermost, then the requested locale's
        truncation chain, so an organization's `ja` label beats a standard
        `ja-JP` label for a `ja-JP` reader (same language).
        Phase "default_locale": only the standard layer, in the default
        locale (Owner direction 2026-12-14: fall back to the standard display).
        """
        primary, default = self._locale_chains(locale_tag)
        path = [("requested", t, c, l) for (t, c) in self._scope_chain(tenant, contexts) for l in primary]
        path += [("default_locale", t, c, l)
                 for (t, c) in self._scope_chain(tenant, contexts, standard_only=True) for l in default]
        return path

    @staticmethod
    def _form_chain(form: str, count, locale_tag: str) -> list[str]:
        if form == "plural":
            cat = loc.plural_category(locale_tag, count)
            return list(dict.fromkeys([f"plural.{cat}", "plural.other", "default"]))
        if form == "short":
            return ["short", "default"]
        return ["default"]

    # --------------------------------------------------------------- resolve
    def resolve(self, concept: str, *, tenant: str | None = None, locale: str | None = None,
                contexts=None, use: str | None = None, form: str = "default",
                count: int | None = None) -> dict:
        """Resolve one display unit. See docs/contracts/terminology-core-public-contract-spec.md."""
        self._check_tenant(tenant)
        contexts = self._check_contexts(contexts)
        requested = locale or self.default_locale
        path = self.lookup_path(tenant, requested, contexts)
        if use is not None and use not in USES:
            raise TerminologyError("invalid_request", f"use must be one of {USES}")
        if form not in REQUEST_FORMS:
            raise TerminologyError("invalid_request", f"form must be one of {REQUEST_FORMS}")
        if form == "plural":
            if not isinstance(count, int) or isinstance(count, bool) or count < 0:
                raise TerminologyError("invalid_request", "plural form requires a non-negative integer count")
        c = self._concept(concept)
        base = {
            "request": {"concept": concept, "tenant": tenant, "locale": loc.canonicalize(requested),
                        "contexts": list(contexts), "use": use, "form": form, "count": count},
            "snapshot": self.snapshot,
        }
        if c is None:
            return {**base, "status": "unknown_concept", "concept": None, "text": None,
                    "display_fallback": concept, "warnings": []}
        default_use = USES_BY_KIND[c.kind][0]
        use = use or default_use
        base["request"]["use"] = use
        if use not in USES_BY_KIND[c.kind]:
            raise TerminologyError("use_not_allowed", f"{c.kind} {c.key} has no {use!r} display unit")

        warnings = []
        if c.status == "deprecated":
            warnings.append({"code": "concept_deprecated", "replaced_by": c.replaced_by})
        elif c.status == "retired":
            warnings.append({"code": "concept_retired", "replaced_by": c.replaced_by})

        primary = loc.chain(requested)
        rank = 0
        for phase, scope_tenant, ctx, loc_tag in path:
            for f in self._form_chain(form, count, loc_tag):
                rank += 1
                slot = (scope_tenant, ctx, loc_tag, c.key, use, f)
                hit = self._labels.get(slot)
                if hit is None:
                    continue
                if hit is _CONFLICT:
                    warnings.append({"code": "conflict_skipped", "slot": _slot_dict(slot)})
                    continue
                return {
                    **base,
                    "status": "resolved",
                    "concept": c.to_ref(),
                    "text": hit.value,
                    "locale": hit.locale,
                    "direction": loc.direction(hit.locale),
                    "use": use,
                    "form": f,
                    "source": {"layer": hit.layer, "tenant": hit.tenant, "context": hit.context,
                               "pack": hit.pack, "version": hit.version, "rank": rank,
                               "phase": phase},
                    "fallback": {"locale": hit.locale not in primary,
                                 "locale_truncated": hit.locale != primary[0],
                                 "form": f != (f"plural.{loc.plural_category(loc_tag, count)}"
                                               if form == "plural" else form),
                                 "scope": hit.tenant != tenant,
                                 "context": hit.context != (contexts[0] if contexts else None)},
                    "warnings": warnings,
                }
        return {**base, "status": "missing", "concept": c.to_ref(), "text": None,
                "display_fallback": c.key, "warnings": warnings}

    # ---------------------------------------------------------------- format
    def format_message(self, concept: str, params: dict | None = None, **kw) -> dict:
        """Resolve a message label and substitute plain-text params.

        Returns the text plus `parts` so renderers can escape / isolate each
        parameter independently (see render.py).
        """
        params = params or {}
        if not isinstance(params, dict):
            raise TerminologyError("invalid_request", "params must be an object")
        result = self.resolve(concept, use="message", **kw)
        if result["status"] != "resolved":
            return result
        c = self.concepts[result["concept"]["key"]]
        for name, value in params.items():
            if name not in c.params:
                raise TerminologyError("invalid_param", f"{c.key} has no param {name!r}")
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise TerminologyError("invalid_param", f"param {name!r} must be string or integer")
            if isinstance(value, str) and (len(value) > text.PARAM_MAX or text.forbidden_characters(value)):
                raise TerminologyError("invalid_param", f"param {name!r} has forbidden characters or is too long")
        template = result["text"]
        parts, pos = [], 0
        for m in text.PLACEHOLDER_RE.finditer(template):
            if m.start() > pos:
                parts.append({"type": "literal", "text": template[pos:m.start()]})
            name = m.group(1)
            if name not in params:
                raise TerminologyError("missing_param", f"param {name!r} is required by the message")
            parts.append({"type": "param", "name": name, "text": str(params[name])})
            pos = m.end()
        if pos < len(template):
            parts.append({"type": "literal", "text": template[pos:]})
        result["template"] = template
        result["parts"] = parts
        result["text"] = "".join(p["text"] for p in parts)
        return result

    # ---------------------------------------------------------------- search
    def search(self, query: str, *, tenant: str | None = None, locale: str | None = None,
               include_retired: bool = False, limit: int = 20) -> dict:
        """Label/alias lookup. Returns every matching concept; never merges homonyms."""
        self._check_tenant(tenant)
        if not isinstance(query, str) or not query.strip() or len(query) > text.QUERY_MAX \
                or text.forbidden_characters(query):
            raise TerminologyError("invalid_request", "query must be 1..100 printable characters")
        if not isinstance(limit, int) or not 1 <= limit <= SEARCH_LIMIT_MAX:
            raise TerminologyError("invalid_request", f"limit must be 1..{SEARCH_LIMIT_MAX}")
        lang = None
        if locale is not None:
            try:
                lang = loc.language(locale)
            except TerminologyError as e:
                raise TerminologyError("invalid_request", str(e)) from None
        q = text.normalize_for_search(query)
        best: dict[str, tuple] = {}
        for entry, via in [(e, "label") for e in self._search_entries] + [(a, "alias") for a in self._aliases]:
            if entry.tenant is not None and entry.tenant != tenant:
                continue  # tenant isolation: never consult another tenant's dictionary
            if lang and loc.language(entry.locale) != lang:
                continue
            c = self.concepts[entry.concept]
            if c.status == "retired" and not include_retired:
                continue
            v = text.normalize_for_search(entry.value)
            if v == q:
                score = 0
            elif v.startswith(q):
                score = 1
            elif q in v:
                score = 2
            else:
                continue
            key = (score, 0 if entry.tenant else 1, 0 if via == "label" else 1, entry.locale,
                   entry.context or "", entry.value)
            if c.key not in best or key < best[c.key][0]:
                best[c.key] = (key, entry, via)
        ordered = sorted(best.values(), key=lambda t: (t[0][0], t[1].concept))
        candidates = []
        for key, entry, via in ordered[:limit]:
            c = self.concepts[entry.concept]
            candidates.append({
                "concept": c.to_ref(),
                "match": ("exact", "prefix", "substring")[key[0]],
                "via": via,
                "matched_text": entry.value,
                "locale": entry.locale,
                "source": {"layer": entry.layer, "tenant": entry.tenant, "context": entry.context,
                           "pack": entry.pack, "version": entry.version},
            })
        return {"query": query, "normalized": q, "tenant": tenant, "candidates": candidates,
                "ambiguous": len({c["concept"]["key"] for c in candidates}) > 1,
                "truncated": len(ordered) > limit, "snapshot": self.snapshot}

    # ---------------------------------------------------------- snapshot io
    def describe(self) -> dict:
        return {
            "snapshot": self.snapshot,
            "default_locale": self.default_locale,
            "packs": [{"pack": p.pack, "version": p.version, "layer": p.layer, "tenant": p.tenant,
                       "content_hash": p.content_hash} for p in self.packs],
            "available": self.available,
            "concepts": len(self.concepts),
            "labels": sum(1 for v in self._labels.values() if v is not _CONFLICT),
            "conflicts": len(self._conflicts),
            "aliases": len(self._aliases),
        }


def audit_record(result: dict) -> dict:
    """What an audit log should store: stable identity + the text shown then."""
    if result.get("status") != "resolved":
        raise TerminologyError("not_resolved", "only resolved results can be recorded")
    return {
        "concept_key": result["concept"]["key"],
        "concept_id": result["concept"]["id"],
        "text": result["text"],
        "locale": result["locale"],
        "source": {k: result["source"][k] for k in ("layer", "tenant", "context", "pack", "version")},
        "snapshot": result["snapshot"],
    }


def _slot_dict(slot) -> dict:
    tenant, context, locale_tag, concept, use, form = slot
    return {"tenant": tenant, "context": context, "locale": locale_tag,
            "concept": concept, "use": use, "form": form}


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)


__all__ = ["Registry", "audit_record", "canonical_json", "dumps"]
