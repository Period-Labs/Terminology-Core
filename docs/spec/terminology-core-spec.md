---
pdm_version: "0.1"
id: terminology-core-spec
name: Terminology Core Specification
slug: terminology-core-spec
type: specification.core
status: draft
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - period-labs
scope: Terminology-Core
relations:
  - type: required_by
    target: terminology-core-public-contract-spec
  - type: informed_by
    target: reference-implementation-decision
  - type: validated_by
    target: terminology-core-test-plan
---

# Terminology Core Specification

## Purpose

Terminology Core keeps the **meaning and identity** of a business concept fixed while letting the **words** used for it vary by organization, business context, culture and language.

A concept has two stable identifiers: a namespaced key, such as `operation.assignment.commitment`, and an opaque id, such as `opc-0007`. Data, references, permissions, state transitions and audit logs use these identifiers. A label is only what people read. Changing a label never changes an id, a reference, a permission, a state or a meaning. If the meaning is different, it is a different concept.

Terminology Core is not a translation engine, a tag taxonomy, an ontology reasoner, an authorization service or a UI framework. It is not tied to any product either. DNA Operation is the first consumer, but DNA vocabulary belongs to Operation.

## Scope

In scope for the MVP and contract `terminology-core/1`:

- Concept registry: key, id, kind, definition, lifecycle status, replacement, message parameters.
- Dictionaries: labels by locale, tenant, context, use and form; aliases.
- Dictionary validation, with diagnostics that machines can read.
- Deterministic label resolution, with source, version and snapshot.
- Alias and label search that returns several candidates.
- Message formatting with named parameters, and helpers for safe output (HTML and plain text, bidi).
- Version selection and pinning, reproducible snapshots, records for audit logs.
- A compatibility check between concept registry versions.
- A reference implementation in Python using only the standard library, a CLI, test vectors that do not depend on any language, and a sample.

Out of scope, and left to adapters and consumers:

- Persistence: databases and remote stores. The contract is file or data based.
- Admin screens, editing workflows, approval, preview and reset.
- Authentication and authorization. The consumer decides which tenant and contexts a caller may use.
- General machine translation, ontology inference, synonym merging.
- Full CLDR plural rules, grammatical case and gender, list formatting. The MVP includes a CLDR subset for plurals only.
- Rewriting stored free text, such as Library articles or user content.

## Requirements

Terminology Core must keep each business concept's identity (key and id) fixed while its display words vary by tenant, business context and locale. It must resolve a display unit deterministically along one documented path: the requested language first, from the business context through the organization to the standard layer, and then the standard display in the default locale. It must never consult another tenant's dictionary. It must reject invalid dictionary entries and malformed requests with stable diagnostics and error codes, instead of guessing. Every result must report the source, version and snapshot. The result must give renderers what they need to escape and isolate output safely, and it must give consumers what they need to audit and reproduce past displays. The subsections below state each requirement. The language-neutral rules are in the [public contract](../contracts/terminology-core-public-contract-spec.md) and in `test-vectors/`.

### Term model

| Element | Definition | Identity / mutability |
|---|---|---|
| **Concept** | `key` (namespaced, `ns.segment[.segment…]`, lowercase), `id` (opaque), `kind`, `definition` (per locale), `status`, `replaced_by?`, `params[]` (message only) | `key` and `id` are permanent and never reused. `kind` and meaning never change. |
| **Kind** | `entity`, `role`, `state`, `action`, `message` | Decides which display units are allowed. |
| **Label** | Concept + `locale` + `use` + `form` + optional `context` → `value` | Mutable data. Versioned through its pack. |
| **Use** (display unit) | `noun` (entity, role, state), `action` (action), `message` (message) | An action is never assembled as noun + verb. Labels are never concatenated into sentences. |
| **Form** | `default`, `short`, `plural.{zero,one,two,few,many,other}` | Chosen by the request and the plural rules. |
| **Alias** | Concept + locale + optional context → search string | A search aid only. Never an identifier. |
| **Tenant** | Organization or tenant id, such as `org.dna-sample` | Hard isolation boundary. |
| **Context** | Business module or target type, such as `operation.training` or `type:chapter` | Narrows a label inside a tenant or the standard layer. |
| **Locale** | Subset of BCP 47: `lang[-Script][-REGION][-variant]` | Canonical case. Extensions are rejected in the MVP. |
| **Pack** | Versioned file: `layer` = `concepts` \| `standard` \| `tenant` | Unit of import, export, version and audit. |

Ownership. A `concepts` pack owns one or more namespaces. Only the namespace owner defines concepts there. Example: Operation owns `operation.*`. Standard packs supply the default vocabulary. Tenant packs override it for one tenant. A tenant pack can never define concepts. That keeps "the same word, but a different meaning" from sneaking in as a label.

### Resolution

Request: `concept` (key or id), `tenant?`, `locale`, `contexts[]` (most specific first, at most 8), `use?` (defaults to the kind's unit), `form` (`default` \| `short` \| `plural`), `count` (required for `plural`).

The algorithm is deterministic. The first match wins.

```
requested = truncation_chain(locale)                          # ja-JP → [ja-JP, ja]
default   = truncation_chain(default_locale) − requested
tenant_scopes   = [(tenant, ctx) for ctx in contexts] ++ [(tenant, ∅)]     (only when tenant given)
standard_scopes = [(standard, ctx) for ctx in contexts] ++ [(standard, ∅)]
forms   = default            → [default]
          short              → [short, default]
          plural(count, loc) → [plural.<cldr(loc,count)>, plural.other, default]

path  = [(requested,      scope, l) for scope in tenant_scopes ++ standard_scopes for l in requested]
     ++ [(default_locale, scope, l) for scope in standard_scopes                 for l in default]

for (phase, scope, locale) in path:
  for form in forms(locale):
    slot = (scope, locale, concept, use, form)
    if slot is CONFLICT: warn conflict_skipped; continue
    if slot has label:   return it, with source.phase = phase
return status=missing
```

The precedence follows from the path:

1. **The requested language comes first.** Every scope is tried in the requested language before the default locale is considered, so a standard label the reader can read beats a tenant label in another language.
2. **Within the requested language, scope beats region.** The scope loop is outside the truncation loop. A tenant's `ja` label beats a standard `ja-JP` label for a `ja-JP` reader, so adding a regional standard label can never hide an organization's own word. Inside one scope, the more specific tag (`ja-JP`) still beats the shorter one (`ja`).
3. **Tenant beats standard, context beats general.** This gives "business-specific > organization-wide > standard", as Operation #3 asks.
4. **Scope beats form.** A tenant's own word in its default form beats a standard short form. The organization's vocabulary matters more than brevity.
5. **The default locale shows the standard display.** When nothing exists in the requested language, only the standard layer is consulted in the default locale (Owner direction, Issue #1, 2026-12-14; Operation #3 "既定 locale の標準表示"). A tenant label in the default locale is not used for a reader of another language. If the standard layer has no default-locale label either, the result is `missing`. A reader whose requested locale *is* the default locale (or a regional variant of it) is in phase 1 and gets the tenant's words.

Rules:

- **No cross-tenant fallback.** The path only ever holds the requested tenant and the standard layer. An unknown tenant id gets standard labels only. The response does not say whether a tenant exists.
- **Same-rank conflict is refused.** If two packs supply different values for the same slot, the slot is marked as a conflict. Validation reports it as an error. The resolver skips the slot and returns the warning `conflict_skipped`; it never picks one value at random. Identical duplicates are not a conflict.
- **Use never falls back.** If an action label is missing, the result is `missing`. It is never built from a noun.
- **The result** reports `status`, `text`, `locale`, `direction`, `use`, the `form` actually used, `source` (`layer`, `tenant`, `context`, `pack`, `version`, `phase`, `rank`), `fallback` flags (`locale`, `locale_truncated`, `form`, `scope`, `context`), `warnings`, `concept` (`key`, `id`, `kind`, `status`) and `snapshot`.

### Invalid and missing values

| Case | Behaviour |
|---|---|
| Malformed request (locale, tenant, context, key syntax, `use` value, form, or plural without count) | Error `invalid_request`. Nothing is resolved. Request syntax is checked before the concept is looked up. |
| Use not allowed for the kind | Error `use_not_allowed`. |
| Unknown concept | `status: unknown_concept`, `text: null`, `display_fallback: <requested ref>`. |
| No label anywhere on the chain | `status: missing`, `text: null`, `display_fallback: <key>`. The consumer decides how to show it. |
| Invalid label in a dictionary | The entry is dropped at load time with an error diagnostic. Resolution falls back as if the entry were never set. `validate` exits non-zero, and strict loading raises. |
| Structurally invalid pack | The whole pack is dropped with a diagnostic. |
| Two different packs with the same `pack@version` | Both are dropped (`duplicate_pack_version`). An identical file loaded twice only gives a warning. |
| Unknown field in a concept, label or alias (e.g. `contxt`) | The entry is dropped with the error `unknown_entry_field`. It is never read as if the field were absent, because that would widen a context-specific label to the whole scope. |
| Tenant pack whose id does not start with `<tenant>.` | The pack is dropped (`pack_tenant_mismatch`). A tenant cannot publish under another tenant's pack id. |
| Versions of one pack id that disagree on layer or tenant | Every version of that id is dropped (`pack_identity_changed`); the highest version is never chosen. A pin on it is refused. |
| `deprecated` concept | Resolves normally, with warning `concept_deprecated` and `replaced_by`. |
| `retired` concept | Resolves, so historical records can still be shown, with warning `concept_retired`. It is left out of search unless `include_retired` is set. Consumers must not offer it as an input choice. |

### Locale, Unicode and grammar

- Locales use a subset of BCP 47 and are put into canonical case (`en-us` → `en-US`). Fallback truncates the tag: `zh-Hant-TW` → `zh-Hant` → `zh`. There is no likely-subtags mapping in the MVP.
- Plural categories follow CLDR for non-negative integers, for `ja`/`zh`/`ko`… (other), `en`/`de`/… (one/other), `fr` (0 and 1 are one), `ar` (six categories) and `he`. Any other language gets `other`. The form chain still ends at `plural.other` and then `default`.
- `direction` (`ltr` or `rtl`) comes from the script subtag, or from the language when there is no script tag. The output helpers wrap labels and parameters in `<bdi>` (HTML), or in FSI/PDI (plain text, every parameter, whatever its script).
- Labels must be in Unicode NFC, must not be empty, and must not have leading or trailing whitespace. They must not contain controls (Cc), format characters (Cf) other than ZWJ and ZWNJ, private use characters, surrogates, unassigned code points, or line and paragraph separators. All bidi embeddings, overrides and isolates are rejected. Isolation is added only when output is rendered.
- Length limits are in code points: noun 64, noun short 24, action 40, action short 24, message 400, alias 64, definition 1000, query 100, message parameter 200. Limiting by grapheme clusters is left to consumers.
- A message is a whole sentence for each locale and tenant, with `{name}` placeholders. Placeholders must be declared in the concept's `params`. Any other brace is invalid. Parameter values are plain text, are never parsed again, and must be strings or integers without forbidden characters.
- Translation, meaning general-purpose UI text, stays with the consumer's i18n. Terminology Core holds only the words for concepts and the messages that are about concepts.

### Search

- The query must be 1–100 characters with no forbidden characters. It is normalised with NFKC, casefolding and whitespace collapsing. A match is exact, prefix or substring, against labels (except message templates) and aliases.
- Only the standard layer and the requested tenant are searched.
- One candidate is returned per concept. Homonyms come back as separate candidates with `ambiguous: true`. They are never merged.
- Ordering: match quality, then concept key. Inside a concept, the tenant entry is preferred over the standard one, and a label over an alias.
- Search results are suggestions. A consumer must store the concept key or id, never the text the user typed.

### Security and safety contract

- **Authorization is the consumer's job.** The caller states the tenant and contexts. The consumer must have authorized them already. The core guarantees only that one tenant's data is never used for another.
- **Labels are data.** The core never interprets labels as HTML, templates (apart from message placeholders) or code. Consumers must escape on output. `render.html_text` and `render.html_message` are the reference helpers.
- **Labels are not inputs.** Identifiers, permissions and state transitions must use concept keys or ids, never display labels or search text.
- **Resource limits.** A pack may be at most 2 MiB and 20,000 entries. A request may have at most 8 contexts. Search may return at most 50 results.
- **Information leakage.** Responses and warnings only refer to the standard layer and the requested tenant. Validation diagnostics may name every pack, so they are for operators and must not go to end users.

### Versioning, history, snapshots and audit

- Every pack has a semantic version and a content hash (SHA-256 of canonical JSON). By default the highest version of each pack is selected. `pins` can select an exact version, so a past display can be reproduced.
- The **snapshot id** is a hash of the default locale plus the sorted list of (pack, version, content hash). Every response carries it.
- The **audit record** (`audit_record(result)`) stores `concept_key`, `concept_id`, the `text` and `locale` shown at the time, the `source` and the `snapshot`. Logs must keep the key and id. The text is a historical snapshot, not a reference.
- **Change history** lives in version control (one file per pack version, or Git history) or in an adapter's store. The core only needs the selected versions.
- **Concept evolution** is checked by `compat`. A removed key, a changed id, a changed kind, a reused id, a revived concept or a removed message parameter is an error. A changed definition is a warning that needs review, because a new meaning needs a new key.
- **Import and export** use the dictionary JSON format (`docs/contracts/dictionary.schema.json`). `term export --canonical` produces the exact input to the hash.

### Existing foundations: overlap and connection points

These findings come from reading each repository on 2026-12-14. Nothing in those repositories was changed.

| System | What exists | Overlap | Connection point | Not changed |
|---|---|---|---|---|
| **Member-Manager** (Laravel, ICU) | Stable ids with inline `labels{en,ja}` maps on schema types, fields, options and states (`app/Registry/Schema/SchemaDefinition.php`). BCP 47 negotiation in `app/Localization/LocaleFormatter.php`. `reg_scopes` holding `default_locale`. Immutable format policies. A schema `CompatibilityChecker`. | Separating id from label, BCP 47, per-scope default locale, versioned revisions | Use the same BCP 47 grammar. An adapter can import Member-Manager `labels{}` into a standard or tenant pack and map `reg_scopes.code` to a tenant. Member-Manager's label fallback ("first authored label") depends on authoring order. Terminology Core names a default locale instead. | Schemas, `LocaleFormatter`, `FormatPolicy`, `roles.name_*` |
| **Members** (DNA Member System) | `reference-v1`: locale is presentation only and never changes ids or states. `training-types` has `{code, name}`. | Code-based references | DNA vocabulary for role abbreviations and training types can be tenant labels keyed to concepts. Members' codes stay authoritative. | Reference contract, DNA schema |
| **DAM** (Design-Abstraction-Model) | A vocabulary for visual relationships. Labels are treated as "upstream-declared content". | Conceptual only | Terminology Core produces the label text upstream. DAM decides how it is presented. | No terminology records in DAM |
| **PDM** | Document model and front matter | None | This documentation follows PDM types: spec, decision, test plan, runbook. | — |
| **Library** | Glossary-like evidence with competing terms (for example, different expansions of "AD"). The Wiki owns explanations of terms. | Term variants | A concept can link out to a Wiki article later. Article text is never rewritten automatically. | Articles and the Wiki |
| **Existing i18n** (`resources/js/lists/messages.js`, etc.) | Hard-coded UI strings | Generic UI text | Stays as it is. Terminology Core covers concept vocabulary only. | — |
| **Prime Kit** | A PHP utility candidate with no license or release yet. There is no i18n, validation or config capability. | Trivial (`ArrayUtil::get`) | Not used in the reference implementation. See the decision record. | — |

### Acceptance mapping (Issue #1)

| Acceptance criterion | Evidence |
|---|---|
| The same key returns different labels for 2 organizations × 2 languages × 2 contexts | `test-vectors/resolution.json` `accept-*` (8 cases) |
| Internal id, meaning and references are kept after a dictionary change | `resolution.json` `org-dna-ja-pinned-v1`, `term invariance`, `tests/test_core.py::test_id_and_meaning_survive_dictionary_change` |
| Vectors for conflict, invalid values, undefined values, tenant isolation, version pinning and grammatical use | `isolation-and-validation.json`, `resolution.json`, `search.json`, `output-safety.json`, `compatibility.json` |
| Default-locale fallback shows the standard display (Owner direction 2026-12-14) | `resolution.json` `locale-to-default`, `default-locale-*`; contract §3 "Lookup precedence" |
| Operation can develop with a local adapter before the core is finished | `docs/guides/operation-integration-runbook.md` |
