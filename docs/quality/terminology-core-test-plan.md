---
pdm_version: "0.1"
id: terminology-core-test-plan
name: Terminology Core MVP Test Plan
slug: terminology-core-test-plan
type: quality.test-plan
status: draft
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - period-labs
scope: Terminology-Core
relations:
  - type: validates
    target: terminology-core-spec
  - type: depends_on
    target: terminology-core-public-contract-spec
---

# Terminology Core MVP Test Plan

## Scope

This plan verifies three things:

- The reference implementation follows the contract `terminology-core/1`.
- The sample dictionaries are valid.
- The CLI demonstrations work.

These areas are covered:

- Resolution precedence: standard, organization and business context.
- Locale fallback.
- Forms and plurals.
- Undefined, invalid and conflicting values.
- Alias homonyms.
- Tenant isolation.
- Id invariance.
- Version and source.
- Output safety.
- Concept evolution.

## Preconditions

- Python 3.10 or later. No packages to install.
- A clean clone of this repository. Commands run from the repository root, although the CLI also works from any directory.

## Cases

| Suite | File | Count | Covers |
|---|---|---|---|
| Resolution | `test-vectors/resolution.json` | 42 | Standard, organization and business precedence. 2 orgs × 2 locales × 2 contexts. Locale truncation, default locale, locale before scope. RTL. Action units. Short and plural forms. Version pins. Deprecated, retired, missing and unknown. |
| Isolation and validation | `test-vectors/isolation-and-validation.json` | 18 | No cross-tenant fallback. Unknown tenant. Request validation. Same-rank conflicts. Invalid labels skipped (control, bidi override, length, NFC). Diagnostic codes. |
| Search | `test-vectors/search.json` | 9 | Homonyms returned separately. Tenant-isolated aliases. NFKC and casefold. Retired concepts excluded. Message templates are not searchable. |
| Output safety | `test-vectors/output-safety.json` | 9 | Messages. Plural messages. Missing, unknown or unsafe params. Params are not parsed again. Markup labels returned as data. |
| Compatibility | `test-vectors/compatibility.json` | 2 | Removed, re-identified, reused, re-kinded or revived concepts are detected. A compatible evolution passes. |
| Unit and CLI | `tests/test_core.py` | 22 tests | Runs all vectors, plus: locale and plural tables, text rules, snapshot determinism, audit record, strict load, duplicate packs, exhaustive tenant leak check, shared resolver for UI and notifications, HTML and plain-text escaping and bidi isolation, CLI exit codes and JSON from any working directory. |

## Evidence

Reproduction commands:

```sh
python3 bin/term validate
python3 bin/term vectors -v
python3 -m unittest discover -s tests -v
python3 bin/term invariance --tenant org.dna-sample --locale ja \
  --pin-before org.dna-sample.operation=1.0.0 --pin-after org.dna-sample.operation=1.1.0
```

The results are recorded in the PR description and in the Issue #1 completion comment, with the exact commit SHA. CI (`.github/workflows/ci.yml`) runs the same commands on Python 3.10 and 3.12.

## Acceptance Criteria

- `validate` reports `VALID` with 0 errors for `examples/`.
- `vectors` reports every vector passing. `unittest` reports OK.
- `invariance` reports `INVARIANT OK` for both a dictionary version switch and an org/locale switch.
- A deliberately wrong vector makes the runner fail. This was checked during development with a negative vector file.
