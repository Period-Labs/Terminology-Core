---
pdm_version: "0.1"
id: terminology-core-public-contract-spec
name: Terminology Core Public Contract
slug: terminology-core-public-contract-spec
type: specification.core
status: draft
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - period-labs
scope: Terminology-Core
relations:
  - type: depends_on
    target: terminology-core-spec
---

# Terminology Core Public Contract (`terminology-core/1`)

## Purpose

This document defines the data and operations that every implementation and adapter must honour. It does not depend on any programming language. The Python package in `src/` is one implementation. A PHP adapter, a TypeScript adapter or a remote service is conformant when it passes every file in `test-vectors/`.

## Scope

The contract covers the dictionary file format, consumer configuration, the operations `resolve`, `format`, `search`, `validate`, `compat` and `audit_record`, error codes, and the test vector format. Transport (in-process, HTTP, CLI) is not part of the contract. The JSON shapes below are.

## Requirements

### 1. Dictionary pack (`terminology-core.dictionary/1`)

JSON Schema: [`dictionary.schema.json`](dictionary.schema.json). UTF-8 JSON, at most 2 MiB and 20,000 entries.

```json
{
  "format": "terminology-core.dictionary/1",
  "pack": "org.dna-sample.operation",
  "version": "1.1.0",
  "layer": "tenant",
  "tenant": "org.dna-sample",
  "labels": [
    {"concept": "operation.assignment.commitment", "locale": "ja", "value": "コミットメント"},
    {"concept": "operation.action.commit", "locale": "ja", "use": "action", "value": "コミットする"},
    {"concept": "operation.org.community", "locale": "ja", "context": "type:chapter", "value": "チャプター"}
  ],
  "aliases": [{"concept": "operation.action.commit", "locale": "ja", "value": "コミット"}]
}
```

| Field | Rule |
|---|---|
| `layer` | `concepts` (defines concepts, requires `namespaces`), `standard` (labels and aliases, no tenant), `tenant` (labels and aliases, requires `tenant`) |
| concept `key` | `^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$`, at most 128 characters, inside a declared namespace |
| concept `id` | `^[a-z0-9][a-z0-9_-]{2,63}$`, unique, never reused |
| concept `kind` / `status` | `entity\|role\|state\|action\|message` / `active\|deprecated\|retired` |
| label `use` | `noun` (default) \| `action` \| `message`. It must match the kind. |
| label `form` | `default` (default) \| `short` \| `plural.<category>` |
| `context` | `^[a-z][a-z0-9_.:-]{0,63}$` |
| `tenant` | `^[a-z0-9][a-z0-9._-]{1,63}$` |
| `version` | `MAJOR.MINOR.PATCH` |

Text rules: see the spec, "Locale, Unicode and grammar".

### 2. Consumer configuration

```json
{"default_locale": "ja", "paths": ["concepts", "dictionaries"], "pins": {"org.dna-sample.operation": "1.0.0"}}
```

Paths are relative to the config file. A directory is read recursively for `*.json`.

### 3. `resolve`

Request:

```json
{"concept": "operation.assignment.commitment", "tenant": "org.dna-sample", "locale": "ja",
 "contexts": ["operation.training"], "use": null, "form": "default", "count": null}
```

Response (`status: resolved`):

```json
{
  "request": {"concept": "operation.assignment.commitment", "tenant": "org.dna-sample", "locale": "ja",
              "contexts": ["operation.training"], "use": "noun", "form": "default", "count": null},
  "snapshot": "sha256:…",
  "status": "resolved",
  "concept": {"key": "operation.assignment.commitment", "id": "opc-0007", "kind": "entity", "status": "active"},
  "text": "コミットメント",
  "locale": "ja",
  "direction": "ltr",
  "use": "noun",
  "form": "default",
  "source": {"layer": "tenant", "tenant": "org.dna-sample", "context": null,
             "pack": "org.dna-sample.operation", "version": "1.1.0", "rank": 2},
  "fallback": {"locale": false, "locale_truncated": false, "form": false, "scope": false, "context": true},
  "warnings": []
}
```

Other statuses: `missing` and `unknown_concept`, both with `text: null` and `display_fallback`. Warnings: `concept_deprecated`, `concept_retired` (with `replaced_by`), and `conflict_skipped` (with `slot`).

`rank` is the 1-based position on the `locale × scope × form` path. It is meant for diagnostics only. Do not store it.

### 4. `format` (messages)

Request: a `resolve` request with `use` fixed to `message`, plus `params: {name: string|integer}`. The response is the same as `resolve`, plus `template` and `parts`. `text` is the formatted message.

```json
{"template": "{actor}さんが「{session}」の{role}にコミットしました。",
 "parts": [{"type": "param", "name": "actor", "text": "Sample Member A"},
           {"type": "literal", "text": "さんが「"}, "…"],
 "text": "Sample Member Aさんが「サンプル講座 A」のトレーナーにコミットしました。"}
```

Renderers must escape every part, and should isolate parameters (`<bdi>`, or FSI/PDI).

### 5. `search`

Request: `{"query": "コミット", "tenant": "org.dna-sample", "locale": "ja", "include_retired": false, "limit": 20}`

Response: `{query, normalized, tenant, candidates[], ambiguous, truncated, snapshot}`. Each candidate is `{concept, match: exact|prefix|substring, via: label|alias, matched_text, locale, source}`.

### 6. `validate`, `compat`, `audit_record`

- `validate` → `{snapshot, packs[], diagnostics[{severity, code, message, pack, path, …}], valid}`.
- `compat(before, after)` → `{compatible, problems[{severity, code, concept, …}]}`.
- `audit_record(resolved)` → `{concept_key, concept_id, text, locale, source{layer, tenant, context, pack, version}, snapshot}`.

### 7. Error codes

| Code | Meaning |
|---|---|
| `invalid_request` | Malformed locale, tenant, context, concept reference, form, count, query or limit |
| `use_not_allowed` | The requested `use` is not allowed for the concept kind |
| `invalid_param` / `missing_param` | A message parameter is unknown, has the wrong type, has forbidden characters or is too long; or a required one is missing |
| `unknown_pin` | A pin names a pack or version that was not loaded |
| `invalid_dictionary` | Strict load found errors. Details are in `diagnostics`. |
| `not_resolved` | `audit_record` was called on a result that did not resolve |

Diagnostic codes: `unsupported_format`, `invalid_pack_id`, `invalid_version`, `invalid_layer`, `invalid_tenant`, `unexpected_tenant`, `invalid_namespaces`, `layer_mismatch`, `invalid_section`, `pack_too_large`, `invalid_json`, `unreadable`, `invalid_key`, `namespace_violation`, `invalid_concept_id`, `invalid_kind`, `invalid_status`, `invalid_replaced_by`, `invalid_definition`, `invalid_params`, `invalid_entry`, `invalid_locale`, `invalid_context`, `invalid_use`, `invalid_form`, `invalid_label`, `invalid_template`, `invalid_alias`, `unknown_concept`, `use_not_allowed`, `unknown_placeholder`, `label_conflict`, `duplicate_concept_key`, `duplicate_concept_id`, `unknown_replacement`, `duplicate_pack_version`, `pack_identity_changed`. Warnings: `unknown_field`, `non_canonical_locale`, `braces_in_label`, `duplicate_label`, `same_pack_loaded_twice`.

### 8. CLI (reference implementation)

`python3 bin/term <command>`. The exit codes are: 0 for success, 1 for validation, compat or invariance failure, 2 for a contract error (the error JSON goes to stderr), and 3 when the result is `missing` or `unknown_concept`. Every command accepts `--json`, which prints the shapes above.

| Command | Purpose |
|---|---|
| `validate` / `info` | Load the configuration, then print the packs, diagnostics and snapshot |
| `resolve KEY --tenant --locale --context… --use --form --count --pin` | Resolve one label |
| `format KEY --param name=value [--int-params] [--form plural --count N]` | Format a message |
| `search QUERY --tenant --locale [--include-retired]` | Search labels and aliases |
| `demo --tenant --locale --context` | Show the sample training-plan screen and notification |
| `invariance --pin-before/--pin-after, --tenant-after, --locale-after` | Switch dictionaries and prove that ids and data are unchanged |
| `compat BEFORE AFTER` | Check that the concept registry has evolved compatibly |
| `export FILE [--canonical]` | Export a validated pack |
| `vectors [FILES]` | Run the test vectors |

### 9. Test vectors (`terminology-core.vectors/1`)

```json
{"format": "terminology-core.vectors/1", "registry": {"config": "examples/terminology.config.json"},
 "cases": [{"id": "…", "op": "resolve|format|search|registry|compat", "registry": {"pins": {}}, "args": {},
            "expect": {"dotted.path": "value"}, "expect_error": "code"}]}
```

- Paths are relative to the repository root. A case-level `registry` is merged over the file-level one. `compat` cases also take `after`.
- `expect` keys are dotted paths into the response, with list indexes written as numbers. There are three special keys:
  - `candidate_keys`: the ordered list of concept keys returned by search.
  - `diagnostic_codes_include`: diagnostic codes that must be present.
  - `problem_codes`: the sorted list of compat problem codes.
