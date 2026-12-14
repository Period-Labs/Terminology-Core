---
pdm_version: "0.1"
id: reference-implementation-decision
name: Reference implementation approach and Prime Kit adoption
slug: reference-implementation-decision
type: architecture.decision
status: draft
created_at: 2026-12-14
updated_at: 2026-12-14
owners:
  - period-labs
scope: Terminology-Core
relations:
  - type: informs
    target: terminology-core-spec
    evidence: "Issue #1 Owner directive and PR #2 pilot result, 2026-12-13"
---

# Reference implementation approach and Prime Kit adoption

## Context

Issue #1 asks for a runnable reference implementation that DNA Operation can try before its own stack is chosen. It also asks that the core contract stay independent of any language, and that the CLI reproduce resolution, alias search and id invariance.

Facts checked on 2026-12-14:

- **Operation has not chosen a stack.** Open question Q-D3, on Operation PR #2, asks: "Laravel like Member-Manager, or an independent service". It is to be decided in a P0 ADR.
- **The organisation uses several languages.**
  - Member-Manager is PHP/Laravel.
  - Identity-Service, Control-Plane, PDM tooling and Library are Python.
  - Prime Kit is a PHP candidate.
- **The runtimes available to the worker** are Python 3.12 and PHP 8.3. Node is not installed.
- **Prime Kit** has no license and no release.
  - Its code exists only in draft PR #1.
  - Its capabilities are array, args, value, image and template utilities. It has no i18n, validation or config loading.
- **Pilot PR #2** in this repository uses only `ArrayUtil::get` to tell "configured / explicit empty / explicit null / missing" apart on synthetic data. Its CI (Composer install and verify) passes. It does not change the domain contract.

Options compared:

| Option | Pros | Cons |
|---|---|---|
| **A. Python 3.10+, standard library only** | No installation. Runs from a clean clone. `unicodedata` provides NFC/NFKC and bidi classes. `unittest` is built in. It matches the existing Python tooling (PDM, Control-Plane). | If Operation picks Laravel, it needs a PHP adapter or a sidecar CLI. |
| B. PHP 8.x library (Composer) | Embeds directly if Operation follows Member-Manager. It could reuse Prime Kit later. | Needs Composer and an autoloader to be clean. It ties the "language-neutral" reference to the most likely consumer before the stack decision. Prime Kit cannot be a formal dependency yet. |
| C. TypeScript/Node | Shared by browser and server. | Node is not available on the worker. It adds a build step. No current consumer uses it. |
| D. Service (HTTP) first | Neutral for every consumer. | Deployment is out of scope. Authentication and authorization would have to be designed now. |

## Decision

1. **The contract is the product.**
   - The dictionary format, its JSON Schema, the operation and response shapes, and the error codes are defined in `docs/contracts/`.
   - The `test-vectors/*.json` files are executable acceptance criteria for any implementation.
2. **The reference implementation is option A**, Python 3.10+ with the standard library only (`src/terminology_core`, `bin/term`). It is a reference and a CLI sample. It is not yet a production runtime.
3. **A PHP port is the expected next implementation** if Operation's Q-D3 chooses Laravel. It must pass the same vectors. Until then, Operation can call the CLI with `--json`, or port the small resolver, which is about 300 lines.
4. **Prime Kit: not adopted in the core for now. The pilot result is recorded.**
   - PR #2 shows that `ArrayUtil::get` can tell an explicit `null` or `''` apart from a missing key. Terminology Core needs exactly this distinction, between "not set" (fall back) and "set but invalid" (reject the entry and fall back with a diagnostic). Native `array_key_exists` (PHP) or `in` (Python) already provides it.
   - Prime Kit has no capability yet for the parts that carry risk here: BCP 47, Unicode validation, plural rules and escaping.
   - Prime Kit's `TemplateFormatter` does plain substitution without escaping, so it must **not** be used for message rendering. The contract requires each part to be escaped and parameters to be isolated.
   - Revisit when a PHP port is written. Use the standard library first. A Prime Kit capability that has been checked may be used only after it has an independent audit, a license and a release, as the Owner directed on 2026-12-13.
5. **Persistence, admin UI and authorization stay in adapters.** The core takes the files or data the consumer passes in, plus the tenant the consumer has authorized.

## Consequences

- Anyone can run the demo and the tests from a clean clone with only `python3`. CI runs the same commands on Python 3.10 and 3.12.
- The behaviour Operation relies on is pinned by the vectors, not by the Python code. Changing the implementation language later does not change the contract.
- PR #2 stays an independent pilot. This decision neither merges it nor depends on it.
- Plural rules cover a subset of CLDR. Grammatical case and gender are not modelled. Both are documented as limits, and per-locale whole-sentence messages are the workaround.
- If Operation needs an HTTP service, it is a new adapter that has to be designed, with authentication and deployment approval. It is not part of this work order.
