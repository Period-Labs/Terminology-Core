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

- Python 3.10 or later. No packages to install for the core. The optional schema conformance test uses `jsonschema` (CI installs `jsonschema==4.23.0`); without it that one test is skipped.
- A clean clone of this repository. Commands run from the repository root, although the CLI also works from any directory.

## Cases

| Suite | File | Count | Covers |
|---|---|---|---|
| Resolution | `test-vectors/resolution.json` | 50 | Standard, organization and business precedence. 2 orgs × 2 locales × 2 contexts. Locale truncation, default-locale fallback to the standard display only, scope before region within one language, requested language before default locale. RTL. Action units. Short and plural forms. Version pins. Deprecated, retired, missing and unknown. |
| Isolation and validation | `test-vectors/isolation-and-validation.json` | 31 | No cross-tenant fallback. Unknown tenant. Request validation, including `use` before concept lookup. Same-rank conflicts. Closed entry objects (`unknown_entry_field`). Tenant-bound pack ids and fail-closed pack identity. Schema-aligned structural rules. Invalid labels skipped (control, bidi override, length, NFC). Diagnostic codes. |
| Search | `test-vectors/search.json` | 9 | Homonyms returned separately. Tenant-isolated aliases. NFKC and casefold. Retired concepts excluded. Message templates are not searchable. |
| Output safety | `test-vectors/output-safety.json` | 9 | Messages. Plural messages. Missing, unknown or unsafe params. Params are not parsed again. Markup labels returned as data. |
| Compatibility | `test-vectors/compatibility.json` | 2 | Removed, re-identified, reused, re-kinded or revived concepts are detected. A compatible evolution passes. |
| Unit and CLI | `tests/test_core.py` | 28 tests | Runs all vectors, plus: the exact lookup path, default-locale `missing` when only a tenant label exists, strict rejection of unknown fields, refused pin on an identity-changed pack, every schema-rejected example or fixture is also rejected by the loader (needs the optional `jsonschema` package; CI installs it; this is not a proof of full schema parity, see contract §1), locale and plural tables, text rules, snapshot determinism, audit record, strict load, duplicate packs, exhaustive tenant leak check, shared resolver for UI and notifications, HTML and plain-text escaping and bidi isolation of every parameter (RTL and LTR messages), CLI exit codes and JSON from any working directory. |

### Revision for the independent evaluation (Issue #1, B audit on `ca1d36d`)

| Finding | Change | Evidence |
|---|---|---|
| R1 default-locale fallback (Owner direction) | The default-locale phase consults only the standard layer. | `resolution.json` `locale-to-default`, `default-locale-standard-only-context`, `default-locale-is-requested-keeps-tenant`, `default-locale-region-of-default-keeps-tenant`, `requested-locale-tenant-beats-default-locale`; `test_lookup_path_order`, `test_default_locale_standard_only_even_without_standard_label` |
| R2 region hid the tenant label | Scope is outer, the truncation chain inner, within the requested language. | `resolution.json` `scope-before-region-*`, `region-before-base-same-scope`, `region-standard-when-tenant-lacks-concept` (fixture `regional/`) |
| R3 unknown entry fields ignored | Concept, label and alias objects are closed; `unknown_entry_field` rejects the entry. | `isolation-and-validation.json` `unknown-entry-field-*`, `unknown-concept-field-diagnostic` (fixtures `typo/`, `schema-align/`); `test_strict_rejects_unknown_entry_field` |
| R4 pack id not bound to tenant | Tenant pack ids must start with `<tenant>.`; identity disagreement drops every version. | `isolation-and-validation.json` `pack-tenant-mismatch-diagnostic`, `pack-takeover-*`, `pack-identity-changed-*` (fixtures `takeover/`, `identity/`); `test_pin_on_identity_changed_pack_is_refused` |
| N1 schema and loader disagreed | `tenant: null`, missing `concepts`, `null` optional fields and non-string `description` are loader errors. Known residual differences without effect on resolution are listed in contract §1. | `schema-align-diagnostics`; `test_schema_never_more_lenient_than_loader` |
| N2 only RTL params isolated | Every plain-text parameter is wrapped in FSI … PDI. | `test_plain_params_all_isolated`, `test_plain_ltr_params_isolated_in_rtl_message` |
| N3 `use` checked after concept lookup | Request syntax is validated first. | `invalid-use-unknown-concept`, `invalid-use-known-concept` |

## Evidence

Reproduction commands:

```sh
python3 bin/term validate
python3 bin/term vectors -v
python3 -m unittest discover -s tests -v
python3 bin/term invariance --tenant org.dna-sample --locale ja \
  --pin-before org.dna-sample.operation=1.0.0 --pin-after org.dna-sample.operation=1.1.0
```

Document conformance uses the official PDM toolchain, pinned to `Period-Labs/Project-Documentation-Model` @ `fad407e`, installed in an isolated virtual environment:

```sh
pdm --root <pdm-checkout> validate docs/spec/terminology-core-spec.md \
  docs/contracts/terminology-core-public-contract-spec.md docs/guides/operation-integration-runbook.md \
  docs/quality/terminology-core-test-plan.md docs/decisions/2026-12-14-reference-implementation-decision.md
```

Every canonical document must be `valid`. Path-mode validation does not cover translation companions or inverse relations. These are checked with the toolchain's graph audit (`pdm_toolchain.validator.audit_graph`) over the five documents and `translations/ja-JP/…`, which must also be `valid`.

The results are recorded in the PR description and in the Issue #1 completion comment, with the exact commit SHA. CI (`.github/workflows/ci.yml`) runs the same commands on Python 3.10 and 3.12.

## Acceptance Criteria

- `validate` reports `VALID` with 0 errors for `examples/`.
- `vectors` reports every vector passing. `unittest` reports OK.
- The official PDM validation and graph audit report `valid` for every canonical document.
- `invariance` reports `INVARIANT OK` for both a dictionary version switch and an org/locale switch.
- A deliberately wrong vector makes the runner fail. This was checked during development with a negative vector file.
