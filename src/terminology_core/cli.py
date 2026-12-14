"""Command line interface. Run `python3 bin/term --help`."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import render
from .compat import compare
from .config import DEFAULT_CONFIG, REPO_ROOT, load_registry
from .errors import TerminologyError
from .loader import canonical_json, load_file
from .registry import audit_record, dumps
from .vectors import run_file

SAMPLE_DATA = REPO_ROOT / "examples" / "data" / "training-plan.sample.json"


def _pins(values) -> dict:
    pins = {}
    for v in values or []:
        pack, sep, version = v.partition("=")
        if not sep:
            raise TerminologyError("invalid_request", f"--pin expects PACK=VERSION, got {v!r}")
        pins[pack] = version
    return pins


def _registry(args, pins_attr="pin"):
    return load_registry(
        config=args.config,
        paths=args.dict or None,
        pins=_pins(getattr(args, pins_attr, None)),
        default_locale=args.default_locale,
    )


def _out(args, obj, human: str | None = None):
    if args.json or human is None:
        print(dumps(obj))
    else:
        print(human)


# ---------------------------------------------------------------- commands

def cmd_validate(args) -> int:
    reg = _registry(args)
    info = reg.describe()
    diags = [d.to_dict() for d in reg.diagnostics]
    errors = [d for d in diags if d["severity"] == "error"]
    if args.json:
        print(dumps({**info, "valid": not errors, "diagnostics": diags}))
    else:
        for p in info["packs"]:
            print(f"pack  {p['pack']}@{p['version']}  layer={p['layer']}"
                  + (f" tenant={p['tenant']}" if p["tenant"] else ""))
        for d in diags:
            print(f"{d['severity']:7} {d['code']}: {d['message']}  [{d.get('path') or d.get('pack')}]")
        print(f"snapshot {info['snapshot']}")
        print(f"concepts={info['concepts']} labels={info['labels']} aliases={info['aliases']} "
              f"conflicts={info['conflicts']} errors={len(errors)}")
        print("VALID" if not errors else "INVALID")
    return 0 if not errors else 1


def cmd_resolve(args) -> int:
    reg = _registry(args)
    r = reg.resolve(args.concept, tenant=args.tenant, locale=args.locale, contexts=args.context,
                    use=args.use, form=args.form, count=args.count)
    if r["status"] == "resolved":
        s = r["source"]
        human = (f"{r['text']}\n  concept={r['concept']['key']} id={r['concept']['id']} "
                 f"status={r['concept']['status']}\n  locale={r['locale']} dir={r['direction']} "
                 f"use={r['use']} form={r['form']}\n  source={s['layer']}"
                 f"{'/' + s['tenant'] if s['tenant'] else ''}"
                 f"{' ctx=' + s['context'] if s['context'] else ''} "
                 f"{s['pack']}@{s['version']} phase={s['phase']} rank={s['rank']}\n  snapshot={r['snapshot']}")
        if r["warnings"]:
            human += "\n  warnings=" + json.dumps(r["warnings"], ensure_ascii=False)
    else:
        human = f"[{r['status']}] display_fallback={r['display_fallback']}"
    _out(args, r, human)
    return 0 if r["status"] == "resolved" else 3


def cmd_format(args) -> int:
    reg = _registry(args)
    params = {}
    for p in args.param or []:
        k, sep, v = p.partition("=")
        if not sep:
            raise TerminologyError("invalid_request", f"--param expects NAME=VALUE, got {p!r}")
        params[k] = int(v) if v.isdigit() and args.int_params else v
    r = reg.format_message(args.concept, params, tenant=args.tenant, locale=args.locale,
                           contexts=args.context, form=args.form, count=args.count)
    if r["status"] == "resolved":
        human = f"{render.plain_message(r)}\n  html: {render.html_message(r)}"
    else:
        human = f"[{r['status']}] display_fallback={r['display_fallback']}"
    _out(args, r, human)
    return 0 if r["status"] == "resolved" else 3


def cmd_search(args) -> int:
    reg = _registry(args)
    r = reg.search(args.query, tenant=args.tenant, locale=args.locale,
                   include_retired=args.include_retired, limit=args.limit)
    lines = [f"query={r['query']!r} candidates={len(r['candidates'])} ambiguous={r['ambiguous']}"]
    for c in r["candidates"]:
        src = c["source"]
        lines.append(f"  {c['match']:9} {c['via']:5} {c['matched_text']!s:20} -> {c['concept']['key']} "
                     f"(id={c['concept']['id']}, {c['concept']['status']}) "
                     f"[{src['layer']}{'/' + src['tenant'] if src['tenant'] else ''} {c['locale']}]")
    _out(args, r, "\n".join(lines))
    return 0


def cmd_info(args) -> int:
    reg = _registry(args)
    _out(args, reg.describe())
    return 0


def cmd_export(args) -> int:
    pack, diags = load_file(args.file)
    if pack is None or any(d.severity == "error" for d in diags):
        print(dumps([d.to_dict() for d in diags]), file=sys.stderr)
        return 1
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    data.pop("$schema", None)
    print(canonical_json(data) if args.canonical else dumps(data))
    return 0


def _demo_model(reg, tenant, locale, contexts):
    data_bytes = SAMPLE_DATA.read_bytes()
    data = json.loads(data_bytes)

    def term(key, **kw):
        r = reg.resolve(key, tenant=tenant, locale=locale, contexts=contexts, **kw)
        return r

    sessions = {s["id"]: s for s in data["sessions"]}
    headers = {k: term(k) for k in ("operation.training.plan", "operation.training.session",
                                    "operation.assignment.role", "operation.assignment.assignee",
                                    "operation.assignment.status")}
    rows = []
    for a in data["assignments"]:
        status = term(a["status"])
        action_key = "operation.action.withdraw" if a["status"].endswith(".committed") else "operation.action.commit"
        rows.append({
            "assignment_id": a["id"],
            "session_id": a["session"],
            "session_title": sessions[a["session"]]["title"],
            "date": sessions[a["session"]]["date"],
            "role_key": a["role"],
            "role": term(a["role"]),
            "member_ref": a["member_ref"],
            "member_display": a["member_display"],
            "status_key": a["status"],
            "status": status,
            "action_key": action_key,
            "action": term(action_key, use="action"),
        })
    committed = next(r for r in rows if r["status_key"].endswith(".committed"))
    # The notification uses the same resolver and snapshot as the screen.
    notice = reg.format_message(
        "operation.message.commitment_confirmed",
        {"actor": committed["member_display"], "role": committed["role"]["text"] or committed["role_key"],
         "session": committed["session_title"]},
        tenant=tenant, locale=locale, contexts=contexts)
    open_count = sum(1 for r in rows if r["status_key"].endswith(".open"))
    open_notice = reg.format_message("operation.message.open_slots", {"count": open_count},
                                     tenant=tenant, locale=locale, contexts=contexts,
                                     form="plural", count=open_count)
    return {
        "setting": {"tenant": tenant, "locale": locale, "contexts": list(contexts or [])},
        "snapshot": reg.snapshot,
        "data_sha256": hashlib.sha256(data_bytes).hexdigest(),
        "plan_id": data["plan"]["id"],
        "headers": headers,
        "rows": rows,
        "notifications": [notice, open_notice],
        "audit_example": audit_record(committed["status"]) if committed["status"]["status"] == "resolved" else None,
    }


def _t(r):
    return r["text"] if r.get("status") == "resolved" else f"[{r.get('display_fallback')}]"


def cmd_demo(args) -> int:
    reg = _registry(args)
    m = _demo_model(reg, args.tenant, args.locale, args.context)
    if args.json:
        print(dumps(m))
        return 0
    h = m["headers"]
    s = m["setting"]
    print(f"=== {_t(h['operation.training.plan'])} ({m['plan_id']}) ===")
    print(f"setting: tenant={s['tenant'] or '(standard)'} locale={s['locale']} contexts={s['contexts']}")
    print(f"snapshot: {m['snapshot']}")
    print()
    print(f"{_t(h['operation.training.session'])} | {_t(h['operation.assignment.role'])} | "
          f"{_t(h['operation.assignment.assignee'])} | {_t(h['operation.assignment.status'])} |")
    for r in m["rows"]:
        print(f"- {r['session_id']} {r['date']} {r['session_title']} | {_t(r['role'])} | "
              f"{r['member_display'] or '-'} | {_t(r['status'])} | [ {_t(r['action'])} ]")
        print(f"    ids: assignment={r['assignment_id']} role={r['role_key']} "
              f"status={r['status_key']} action={r['action_key']} member_ref={r['member_ref']}")
    print()
    print("notifications (same resolver):")
    for n in m["notifications"]:
        print("  text: " + (render.plain_message(n) if n["status"] == "resolved" else _t(n)))
        print("  html: " + render.html_message(n))
    print()
    print(f"sample data sha256: {m['data_sha256']} (unchanged by terminology settings)")
    return 0


def cmd_invariance(args) -> int:
    before_reg = _registry(args, "pin_before")
    after_reg = _registry(args, "pin_after")
    before = _demo_model(before_reg, args.tenant, args.locale, args.context)
    after = _demo_model(after_reg, args.tenant_after or args.tenant, args.locale_after or args.locale,
                        args.context_after or args.context)

    def ids(m):
        return [(r["assignment_id"], r["session_id"], r["role_key"], r["status_key"], r["member_ref"],
                 r["role"]["concept"]["id"], r["status"]["concept"]["id"]) for r in m["rows"]]

    checks = {
        "data_sha256_equal": before["data_sha256"] == after["data_sha256"],
        "assignment_ids_roles_status_equal": ids(before) == ids(after),
        "concept_ids_equal": all(
            before_reg.concepts[k].id == after_reg.concepts[k].id for k in before_reg.concepts),
    }
    changes = []
    for key, c in sorted(before_reg.concepts.items()):
        if c.kind == "message":
            continue
        rb = before_reg.resolve(key, tenant=before["setting"]["tenant"], locale=before["setting"]["locale"],
                                contexts=before["setting"]["contexts"])
        ra = after_reg.resolve(key, tenant=after["setting"]["tenant"], locale=after["setting"]["locale"],
                               contexts=after["setting"]["contexts"])
        if rb["text"] != ra["text"]:
            changes.append({"concept": key, "id": c.id, "before": rb["text"], "after": ra["text"]})
    out = {"before": {"setting": before["setting"], "snapshot": before["snapshot"]},
           "after": {"setting": after["setting"], "snapshot": after["snapshot"]},
           "label_changes": changes, "checks": checks, "ok": all(checks.values())}
    if args.json:
        print(dumps(out))
    else:
        print(f"before: {before['setting']} snapshot={before['snapshot'][:19]}…")
        print(f"after:  {after['setting']} snapshot={after['snapshot'][:19]}…")
        print("label changes (display only):")
        for c in changes:
            print(f"  {c['concept']} (id={c['id']}): {c['before']} -> {c['after']}")
        for k, v in checks.items():
            print(f"  {'PASS' if v else 'FAIL'} {k}")
        print("INVARIANT OK" if out["ok"] else "INVARIANT BROKEN")
    return 0 if out["ok"] else 1


def cmd_compat(args) -> int:
    before = load_registry(paths=[args.before], default_locale="en")
    after = load_registry(paths=[args.after], default_locale="en")
    r = compare(before, after)
    human = "\n".join([f"compatible={r['compatible']}"] +
                      [f"  {p['severity']} {p['code']} {p['concept']}" for p in r["problems"]])
    _out(args, r, human)
    return 0 if r["compatible"] else 1


def cmd_vectors(args) -> int:
    files = args.files or sorted((REPO_ROOT / "test-vectors").glob("*.json"))
    total = failed = 0
    for f in files:
        for case_id, failures in run_file(Path(f), REPO_ROOT):
            total += 1
            if failures:
                failed += 1
                print(f"FAIL {Path(f).name}::{case_id}")
                for msg in failures:
                    print(f"     {msg}")
            elif args.verbose:
                print(f"ok   {Path(f).name}::{case_id}")
    print(f"{total - failed}/{total} vectors passed")
    return 0 if failed == 0 else 1


# -------------------------------------------------------------------- main

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=None,
                        help=f"consumer config (default: {DEFAULT_CONFIG.relative_to(REPO_ROOT)})")
    common.add_argument("--dict", action="append", help="dictionary file or directory (overrides config paths)")
    common.add_argument("--default-locale", default=None)
    common.add_argument("--json", action="store_true", help="print the contract JSON")

    scoped = argparse.ArgumentParser(add_help=False)
    scoped.add_argument("--tenant", default=None, help="tenant id, e.g. org.dna-sample (omit for standard)")
    scoped.add_argument("--locale", default=None, help="BCP 47 tag, e.g. ja, en-US, ar")
    scoped.add_argument("--context", action="append", default=None,
                        help="context, most specific first; repeatable (e.g. operation.training, type:chapter)")
    scoped.add_argument("--pin", action="append", help="PACK=VERSION")

    p = argparse.ArgumentParser(prog="term", description="Terminology Core reference CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("validate", parents=[common], help="load and validate dictionaries")
    s.add_argument("--pin", action="append")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("info", parents=[common], help="snapshot and selected packs")
    s.add_argument("--pin", action="append")
    s.set_defaults(fn=cmd_info)

    s = sub.add_parser("resolve", parents=[common, scoped], help="resolve a display label")
    s.add_argument("concept", help="concept key or id")
    s.add_argument("--use", choices=["noun", "action", "message"], default=None)
    s.add_argument("--form", choices=["default", "short", "plural"], default="default")
    s.add_argument("--count", type=int, default=None)
    s.set_defaults(fn=cmd_resolve)

    s = sub.add_parser("format", parents=[common, scoped], help="format a message with params")
    s.add_argument("concept")
    s.add_argument("--param", action="append", help="NAME=VALUE")
    s.add_argument("--int-params", action="store_true", help="treat all-digit values as integers")
    s.add_argument("--form", choices=["default", "plural"], default="default")
    s.add_argument("--count", type=int, default=None)
    s.set_defaults(fn=cmd_format)

    s = sub.add_parser("search", parents=[common, scoped], help="alias / label search")
    s.add_argument("query")
    s.add_argument("--include-retired", action="store_true")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("demo", parents=[common, scoped], help="sample training-plan screen + notification")
    s.set_defaults(fn=cmd_demo)

    s = sub.add_parser("invariance", parents=[common, scoped],
                       help="switch dictionary/setting and prove ids/data are unchanged")
    s.add_argument("--pin-before", action="append")
    s.add_argument("--pin-after", action="append")
    s.add_argument("--tenant-after")
    s.add_argument("--locale-after")
    s.add_argument("--context-after", action="append")
    s.set_defaults(fn=cmd_invariance)

    s = sub.add_parser("compat", parents=[common], help="concept registry compatibility (before -> after)")
    s.add_argument("before", type=Path)
    s.add_argument("after", type=Path)
    s.set_defaults(fn=cmd_compat)

    s = sub.add_parser("export", parents=[common], help="export a validated pack")
    s.add_argument("file", type=Path)
    s.add_argument("--canonical", action="store_true", help="sorted, compact (hash input)")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("vectors", help="run language-neutral test vectors")
    s.add_argument("files", nargs="*", type=Path)
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_vectors)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except TerminologyError as e:
        print(dumps(e.to_dict()), file=sys.stderr)
        return 2
