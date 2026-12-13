"""Concept-registry compatibility check between two snapshots.

Keys and ids are permanent: a concept may be deprecated or retired, never
deleted, re-keyed, re-kinded or revived. A changed definition is reported for
human review because the meaning of a key must not change; a different
meaning needs a new key.
"""

from __future__ import annotations

from .registry import Registry

_STATUS_ORDER = {"active": 0, "deprecated": 1, "retired": 2}


def compare(before: Registry, after: Registry) -> dict:
    problems = []

    def add(severity, code, key, **extra):
        problems.append({"severity": severity, "code": code, "concept": key, **extra})

    for key, old in sorted(before.concepts.items()):
        new = after.concepts.get(key)
        if new is None:
            add("error", "concept_removed", key, id=old.id)
            continue
        if new.id != old.id:
            add("error", "concept_id_changed", key, before=old.id, after=new.id)
        if new.kind != old.kind:
            add("error", "concept_kind_changed", key, before=old.kind, after=new.kind)
        if _STATUS_ORDER[new.status] < _STATUS_ORDER[old.status]:
            add("error", "concept_revived", key, before=old.status, after=new.status)
        if set(old.params) - set(new.params):
            add("error", "message_params_removed", key, removed=sorted(set(old.params) - set(new.params)))
        if new.definition != old.definition:
            add("warning", "definition_changed", key)
    old_ids = {c.id: c.key for c in before.concepts.values()}
    for key, new in sorted(after.concepts.items()):
        if new.id in old_ids and old_ids[new.id] != key:
            add("error", "concept_id_reused", key, id=new.id, previous_key=old_ids[new.id])
    return {
        "before": before.snapshot,
        "after": after.snapshot,
        "compatible": not any(p["severity"] == "error" for p in problems),
        "problems": problems,
    }
