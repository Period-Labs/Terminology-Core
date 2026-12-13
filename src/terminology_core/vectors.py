"""Runner for the language-neutral test vectors in test-vectors/*.json.

Any implementation of the contract should pass the same files; see
docs/contracts/terminology-core-public-contract-spec.md for the format.
"""

from __future__ import annotations

import json
from pathlib import Path

from .compat import compare
from .config import load_registry
from .errors import TerminologyError

FORMAT = "terminology-core.vectors/1"


def _get(obj, path: str):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part not in cur:
                raise KeyError(path)
            cur = cur[part]
        else:
            raise KeyError(path)
    return cur


def _registry(spec: dict, root: Path):
    return load_registry(
        config=root / spec["config"] if "config" in spec else None,
        paths=[root / p for p in spec.get("paths", [])] or None,
        pins=spec.get("pins"),
        default_locale=spec.get("default_locale"),
    )


def check_expect(actual, expect: dict) -> list[str]:
    failures = []
    for path, want in expect.items():
        if path == "candidate_keys":
            got = [c["concept"]["key"] for c in actual["candidates"]]
        elif path == "diagnostic_codes_include":
            codes = {d["code"] for d in actual["diagnostics"]}
            missing = sorted(set(want) - codes)
            if missing:
                failures.append(f"diagnostics missing {missing}; got {sorted(codes)}")
            continue
        elif path == "problem_codes":
            got = sorted(p["code"] for p in actual["problems"])
            want = sorted(want)
        else:
            try:
                got = _get(actual, path)
            except (KeyError, IndexError, ValueError):
                failures.append(f"{path}: not present")
                continue
        if got != want:
            failures.append(f"{path}: expected {want!r}, got {got!r}")
    return failures


def run_case(case: dict, default_reg, default_spec: dict, root: Path) -> list[str]:
    op = case["op"]
    args = dict(case.get("args", {}))
    try:
        reg = _registry({**default_spec, **case["registry"]}, root) if "registry" in case else default_reg
        if op == "resolve":
            concept = args.pop("concept")
            actual = reg.resolve(concept, **args)
        elif op == "format":
            concept = args.pop("concept")
            actual = reg.format_message(concept, args.pop("params", {}), **args)
        elif op == "search":
            query = args.pop("query")
            actual = reg.search(query, **args)
        elif op == "registry":
            actual = {**reg.describe(), "diagnostics": [d.to_dict() for d in reg.diagnostics]}
        elif op == "compat":
            after = _registry({**default_spec, **case["after"]}, root)
            actual = compare(reg, after)
        else:
            return [f"unknown op {op!r}"]
    except TerminologyError as e:
        if case.get("expect_error") == e.code:
            return []
        return [f"unexpected error {e.code}: {e}"]
    if "expect_error" in case:
        return [f"expected error {case['expect_error']}, got success"]
    return check_expect(actual, case.get("expect", {}))


def run_file(path: Path, root: Path) -> list[tuple[str, list[str]]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{path}: unsupported vector format")
    spec = data.get("registry", {})
    reg = _registry(spec, root)
    return [(case["id"], run_case(case, reg, spec, root)) for case in data["cases"]]
