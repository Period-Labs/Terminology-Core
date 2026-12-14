---
pdm_version: "0.1"
id: operation-integration-runbook
name: Connecting DNA Operation to Terminology Core
slug: operation-integration-runbook
type: operations.runbook
status: draft
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - period-labs
scope: Terminology-Core
relations:
  - type: depends_on
    target: terminology-core-public-contract-spec
---

# Connecting DNA Operation to Terminology Core

## Purpose

This runbook shows DNA Operation how to use Terminology Core for the training-plan, assignment and commit screens and notifications. It applies now, before Operation's stack is fixed and before any core service exists. It also shows how to migrate later without changing data.

What is implemented now:

- The contract and JSON Schema.
- Validation.
- `resolve`, `format` and `search`.
- Versions and pins, snapshots and audit records.
- Compatibility checks.
- The CLI and the reference library.
- Sample dictionaries.

What is not implemented:

- Persistence or a database adapter.
- Admin, editing, preview and reset UI.
- Authorization.
- An HTTP service.
- A PHP port.
- Full CLDR plurals, grammatical case and gender.
- A link-out from Library to a Wiki article.

**The authoritative DNA dictionary lives in Operation.** The files in `examples/` only illustrate the format.

## Preconditions

- Operation has agreed on its concept namespace, for example `operation.*`. Operation owns the concept registry pack for that namespace.
- Operation's authorization layer decides which `tenant` and `contexts` a request may use. The core does not authenticate anyone.
- Python 3.10 or later is available wherever the reference CLI or library runs. A future PHP port must pass `test-vectors/`.
- No production data and no real member names go into dictionaries or examples.

## Procedure

Operation connects in four steps, without changing any Operation data:
1. Lay out its own concept and dictionary packs.
2. Validate them in CI.
3. Resolve labels through a local adapter behind a `TerminologyResolver` interface.
4. Later, swap the adapter for the shared core while keeping the packs, keys and ids unchanged.

Each step is described below.

### 1. Lay out the dictionaries in Operation

Suggested layout inside the Operation repository:

```
terminology/
  terminology.config.json        {"default_locale": "ja", "paths": ["concepts", "dictionaries"], "pins": {}}
  concepts/operation.concepts.json         layer=concepts, namespaces=["operation"]
  dictionaries/standard/operation.ja.json  layer=standard
  dictionaries/standard/operation.en.json
  dictionaries/org-dna/operation.json      layer=tenant, tenant=<DNA tenant id>, pack=<DNA tenant id>.operation
```

Use `examples/` in this repository as a template. Copy it, rename the packs, and replace the sample wording with wording Operation has approved. Rules:

- **Concept keys and ids are permanent.** Allocate ids once, for example `opc-0001`, and never reuse them.
- **Separate display units.** Use a separate action concept for button labels (`operation.action.commit` → 「コミットする」). Never build them as noun + する.
- **Whole-sentence messages.** Notifications are message concepts with `params`. Write one whole sentence per locale and per tenant.
- **Scoped wording.** Wording that applies only to one context, such as Chapter instead of Community, goes in `context` (`type:chapter`). It does not go in the tenant-wide label.
- **Standard default-locale labels for every concept.** A reader whose language has no label gets the **standard** label in the default locale, never the tenant's (contract §3, "Lookup precedence"). Give every non-retired concept a general standard label in the default locale; `validate` warns with `no_standard_default_label` otherwise.
- **Tenant pack ids start with the tenant id.** `pack` must be `<tenant>.<name>`, for example `org.dna-sample.operation`. A pack id never moves between tenants or layers.
- **Only documented fields.** Concept, label and alias objects are closed. A misspelt field (`contxt`) rejects the entry instead of silently widening it.

### 2. Validate in CI

```sh
python3 <core>/bin/term validate --config terminology/terminology.config.json      # exit 1 on any error
python3 <core>/bin/term compat <previous concepts.json> terminology/concepts/operation.concepts.json
```

### 3. Resolve labels (local adapter)

Until the stack is decided, Operation can use the core in one of two ways.

**a) In-process (Python)**, with `PYTHONPATH=<core>/src`. No installation is needed.

```python
from terminology_core.config import load_registry
from terminology_core import render, audit_record

reg = load_registry(config="terminology/terminology.config.json")          # load once per deploy/snapshot
r = reg.resolve("operation.action.commit", tenant=tenant_id, locale=user_locale,
                contexts=["operation.training"])                            # tenant_id already authorized
button_html = render.html_text(r)
msg = reg.format_message("operation.message.commitment_confirmed",
                         {"actor": member_display, "role": role_label, "session": session_title},
                         tenant=tenant_id, locale=recipient_locale)
log_entry["terminology"] = audit_record(r)                                  # key + id + text shown then
```

**b) Out of process (any language)**

```sh
python3 bin/term resolve operation.action.commit --tenant org.dna-sample --locale ja \
  --context operation.training --config terminology/terminology.config.json --json
```

The JSON shapes are defined in `docs/contracts/terminology-core-public-contract-spec.md`. A PHP adapter can call the CLI at build time to produce a cached lookup table. Alternatively, it can port the resolver and run `test-vectors/` against the port.

**Local adapter interface.** Code against an interface like this one, so the implementation behind it can change later:

```
interface TerminologyResolver {
  resolve(conceptKey, {tenant, locale, contexts[], use?, form?, count?}) -> ResolveResult
  format(messageKey, params, {tenant, locale, contexts[], form?, count?}) -> FormatResult
  search(query, {tenant, locale?, includeRetired?, limit?}) -> SearchResult
  snapshot() -> string
}
```

Rules for consumers:

- Store and compare **concept keys or ids**. Never store or compare `text`.
- Use `search` only to suggest candidates. When `ambiguous` is true, the user chooses. Do not merge candidates.
- Escape every label and every message part when rendering, or use the `render` helpers.
- Use the same resolver and the same snapshot for screens and for notifications in one request.
- Treat `status: missing` as a configuration defect. Show `display_fallback` or a neutral placeholder, and report it.
- Lookup order for a tenant user: business context → organization-wide → standard, first in the user's language (region before base tag inside each step, for example `ja-JP` then `ja`), then the **standard** label in the default locale. `source.phase` (`requested` or `default_locale`), `source.pack` and `source.version` say which one was shown.
- Plain-text output (mail, push) wraps every parameter in FSI … PDI. Keep those characters; they are invisible.

### 4. Migrate from the local adapter to the shared core

1. Keep the dictionary files and the concept keys and ids exactly as they are. They are the contract.
2. Replace the adapter implementation (CLI or in-process) with the PHP port or a service. Run `test-vectors/` against it first.
3. If dictionaries move into a database, the storage adapter must export packs in the same JSON format, including version and content hash. That keeps snapshots and audit records reproducible.
4. Admin editing, when it is built, writes new pack versions. It never mutates a pack in place.

## Verification

Run these from this repository to see the behaviour Operation will get:

```sh
python3 bin/term demo --tenant org.dna-sample --locale ja --context operation.training
python3 bin/term demo --locale ja                                    # standard vocabulary, same data
python3 bin/term demo --tenant org.harbor-sample --locale en         # another fictional org, English
python3 bin/term invariance --tenant org.dna-sample --locale ja \
  --pin-before org.dna-sample.operation=1.0.0 --pin-after org.dna-sample.operation=1.1.0
python3 bin/term search コミット --tenant org.dna-sample --locale ja    # two concepts, not merged
python3 bin/term vectors
```

Expected results:

- The screen labels change. The assignment ids, role and status keys, and the sample-data SHA-256 do not.
- `invariance` prints `INVARIANT OK`.
- `vectors` reports that every vector passed.

## Recovery

- **Validation fails after a dictionary edit.** Run `term validate --json` and fix the reported `path`. Entries that fail are skipped at runtime, so the display falls back to the next label. It does not crash.
- **The new dictionary displays wrongly in production.** Pin the previous version (`"pins": {"<pack>": "<previous>"}`) and reload. Nothing else changes, because ids and data are not affected.
- **`label_conflict`.** Two packs of one tenant supply different text at the same rank. Remove one of them. Until then, the resolver ignores both and falls back.
- **`unknown_entry_field`.** Fix the field name at the reported `path`. Until then that entry is ignored and the display falls back.
- **`pack_tenant_mismatch` or `pack_identity_changed`.** Rename the pack id to `<tenant>.<name>`, or remove the stray version. Until then the affected pack (all of its versions, for `pack_identity_changed`) is not used and the display falls back to the standard labels.
- **`compat` reports `concept_removed` or `concept_id_changed`.** Restore the concept. Mark it `deprecated` or `retired` with `replaced_by` instead of deleting it.
