---
id: BE-08
title: "Field Mapping's data model doesn't exist behind the real schema yet — but a POC engine that covers most of it already does"
category: backend
severity: High
source: schema-gap-analysis (ui/src/data/mapping/types.ts, typeDocument/types.ts, types.ts vs src/api/graphql/operator/schema.py and poc/)
status: Closed (commit 82407a8) — see "Resolution (closed)" below
---

## Area

Field Mapping, the ERP type document, status rules and error rules
(`ui/src/data/mapping/types.ts`, `ui/src/data/typeDocument/types.ts`,
`ui/src/data/types.ts`'s `StatusRule`/`ErrorRule` sections) vs. the operator schema's
one-shot mapping support (`MappingJobType`, `submitMapping`/`approveMapping` —
`src/api/graphql/operator/schema.py:1407-1562`, `types.py:306-324`) **and** a standalone
proof of concept at `poc/backend/app/engine/` that already implements most of what's
missing.

## Problem

The operator schema's mapping support is a **one-shot onboarding proposal**: upload sample
ERP exports, an LLM guesses `erp_field -> canonical_field` with a confidence score
(`MappingEntryType`), an operator approves the whole job once, and that hands off to
`erp-agent-service` to generate adapter code as a PR (`adapterRun`). There is no concept of
editing, versioning, or re-visiting a mapping after that. It's submitted *through* one
`erp_instance_id` (to know which credentials to pull samples with), but the resulting
`mapping_status` (`types.py:109-112`, ADR-0022) is tracked per **ERP type**, shared across
every instance of it — so there's no connection-level override today, which is the part
actually missing relative to `mapping/types.ts`'s `connectionId`/`replaces`.

The revamped UI's three tabs — Field Mapping, Status rules, Error handling — all edit what
`typeDocument/types.ts` calls **one JSON document per ERP type** (`DocumentView.tabMap`:
"which tab edits which part of the file"), with version history, a diff view, a set of
named checks (`syntax | schema | examples | connections | secrets | approval`), and a
per-connection "merged" read-only view (type's document + that connection's own changes).
Within that document, Field Mapping alone wants a `transform` kind per field (`copy |
lookup | translate | calculate | condition | fixed | rules | format | unset`), a structured
formula, a missing-value policy, and a live test/saved-examples calculator
(`mapping/types.ts`). None of this — transform kinds, formulas, missing-value policy, test
runner, document versioning/diff/checks, or connection-level override precedence — exists
behind the operator schema today.

**But it isn't a green field** — it's also not as close a match as it first looks; read the
actual modules, not just the POC's README, before scoping work off it:

- `mapping.py`'s rule keys are `from` (copy), `const` (fixed), `template`, `each`+`map`
  (repeat-per-line), plus `lookup`, `value_map`, `multiply`, `format`
  (`text|number|upper|sap_date`), `max_length`. That covers the UI's `copy`, `fixed`,
  `lookup`/`translate` (via `value_map`), and `rules`-ish repeat — but there is **no**
  `condition` transform, no `calculate` beyond a plain multiply, and no `unset`. And
  there's no missing-value *policy* concept at all (`leave_empty | hold |
  use_connection_setting`) — a missing value is either `default`, `required` (raises/marks
  an error), or silently dropped; there's nothing resembling "hold" or "use the
  connection's setting."
- `preview.py` has `build_request` (dry run), `mapping_rows` (the field-mapping table,
  each row marked Standard/Overridden/Removed — a good match for `MappingSet.fields`), and
  `map_status` (first-rule-wins status evaluation with origin tracking — a good match for
  `StatusTrial`). It does **not** have a live-test-against-a-saved-example runner: there's
  no way to feed one field an arbitrary typed value and compare the result to a saved
  expectation, independent of a full sample order. `live.py` is a different, closely
  related piece worth knowing about too: a per-field "where did this value come from"
  live-preview-while-typing engine (`order.<field>`, `settings.<key>`, `lookup:<list>`,
  etc.) — a strong match for the Request Tester's `RequestPart.comesFrom`/`UrlSegment`
  tracking (see BE-12), not for the mapping live-test feature.
- `merge.py` is explicit that **only** `operations.{body,query,extract}` and
  `status_rules_extra` can be overridden per instance — error rules and login stay on the
  profile, enforced (`"'{key}' cannot be changed per instance; change it on the ERP
  profile"`). The UI's `ChangeKind` includes `"error_rule"` as something a connection can
  override (`connections/types.ts:39`) — that directly conflicts with the POC's rule. This
  needs a decision, not a straight port: either the UI's error-rule-override case is wrong,
  or the real backend's merge rule needs to allow more than the POC does.
- Biggest omission: **the POC never sends anything.** Real order delivery runs through
  per-ERP coded adapters (`netsuite_adapter.py`, `odoo_adapter.py`, `sap_adapter.py`) plus
  the `erp-agent-service` codegen handoff (`approveMapping`/`adapterRun`) — editing a
  mapping document, even once it's real, changes nothing in production until that adapter
  code is regenerated and deployed, or until the config-engine approach replaces the
  adapters outright. Which of those two it is (config engine driving requests directly vs.
  config engine as a step that still ends in generated adapter code) is an architecture
  decision — see ADR-0021/0022 — not something to default on silently.

Per its own README, the POC "imports nothing from the product in `src/` and the product
imports nothing from it" — it proves the engine's *rules* work, on JSON files, with no
auth and no real ERP calls; it was never meant to be dropped in whole.

## Why it matters

This blocks the entire Field Mapping page, the Status rules page, and the Error handling
page — not just the assistant box (BE-02) or the source-field picker (FE-01), which both
assume an underlying mapping record to edit. The good news the POC changes is the shape of
the work: this isn't "design a mapping engine from scratch," it's "take a proven engine and
put it behind the real schema, real persistence, and real auth."

## Recommended fix

- Treat `poc/backend/app/engine/{models,mapping,merge,preview,live,status}.py` as the
  starting point for the *rule-evaluation* logic, not a reference to redo from memory and
  not a drop-in whole. The main integration work: move its JSON Merge Patch storage
  (`poc/backend/app/store.py`) onto Postgres, add the version history/diff/approval state
  `DocumentView` wants (the POC has no versioning — every save is just the current file),
  extend `mapping.py`'s rule set to cover `condition`/`unset`/a real missing-value policy
  (gaps named above), and expose it through the operator schema instead of the POC's own
  `main.py` HTTP API.
- Resolve the error-rule override conflict: either drop `"error_rule"` from `ChangeKind`
  (matching the POC's "profile only" rule) or extend the merge rule to allow it — pick one
  before building either side.
- Settle the config-engine-vs-codegen question (ADR-0021/0022) explicitly: does this
  engine *replace* the coded adapters for ERPs it covers, or does an approved mapping still
  end in generated adapter code, with the engine only as the editing/preview surface? This
  changes what "approve" even does.
- Decide whether `MappingJobType`'s LLM-guessed output becomes the *seed* of a document
  built this way (pre-filling transform/formula guesses an operator then edits) or stays a
  separate onboarding step that hands off once, same as today.
- There is no existing live-test-against-saved-example runner to reuse — this is new work,
  though it can share `mapping.py`'s `build()`/`Scope` primitives so the calculator and the
  production mapping path are guaranteed to agree once built.
- `live.py`'s per-field origin tracking is a better fit for the Request Tester (BE-12) than
  for this ticket's live-test feature; don't conflate the two.

## Acceptance criteria

- [ ] A decision is recorded on how the POC's engine modules get promoted into `src/` (as
      a new module under `src/modules/integration/mapping/`, most likely) versus how much
      is rewritten, and on the config-engine-vs-codegen question above.
- [ ] `transform` kind is a real, validated value on stored mappings, covering at minimum
      `condition` and a real missing-value policy, neither of which the POC has today.
- [ ] A field's missing-value policy can be read and set.
- [ ] A live test can be run against a stored mapping and compared to a saved example,
      using evaluation logic shared with the real mapping path (new work, not a POC port).
- [ ] The `"error_rule"` connection-override conflict is resolved one way or the other,
      and `ChangeKind`/the merge rule agree.
- [ ] A connection-level mapping override takes precedence over the type-level one for the
      same field, enforced by the backend.
- [ ] The ERP type document gets version history, a diff, and the named checks
      (`syntax | schema | examples | connections | secrets | approval`) `DocumentView`
      expects.
- [ ] Status rules (`StatusRuleSet`/`StatusTrial`) and error handling
      (`ErrorSettings`/`RetryPolicy`) are served from the same document, reusing
      `preview.py`'s `map_status` for the status-rule trial.

## Resolution (closed)

Built `src/modules/integration/erp/type_document/` — a real, Postgres-persisted, versioned
document (migration `0030_erp_type_documents`) covering Field Mapping, Status Rules and
Error Handling together, exposed through the operator schema (`typeDocument`,
`fieldMappings`, `statusRuleSet`, `errorSettings` queries; `saveTypeDocumentDraft`/
`approveTypeDocumentVersion`/`saveConnectionOverrideDraft`/`approveConnectionOverride`
mutations). It's deliberately its own schema, not a serialized `config_engine.Profile`: a
`Profile` describes how to *call* an ERP; this document describes how to *translate*
fields, for an operator to read/approve. `FieldMapping.rule` is a `config_engine.mapping`
rule dict, extended here with the `condition` transform (`cases`) and a real
`leave_empty | hold | use_connection_setting` missing-value policy (`mapping.py`,
`HoldForReview`) — so the live test, saved-example replay and status-rule trial
(`type_document/domain/evaluate.py`) run through the exact same evaluation code real
delivery uses, not a parallel calculator.

**Decisions made, as asked:**
- **`error_rule` dropped from `ChangeKind`** (`ui/src/data/connections/types.ts`). The
  UI's own `ErrorRule`/`ErrorSettings` carry no connection/scope concept at all (unlike
  `StatusRule`'s `scope` field) — they were never designed to be overridden per
  connection, so `ChangeKind` now matches: `field_mapping` and `status_rule` only.
  `config_engine`'s separate, lower-level `merge.py`-style restriction (profile-level HTTP
  error classification can't be overridden per instance) was never actually ported into
  `config_engine` at all (checked: no `merge.py` under `config_engine/`) — it governs a
  different concern (is a response terminal/transient) from this document's `error_rules`
  (reseller-facing action/message/retry), so there was no real structural conflict once
  the two were told apart, only the UI's `error_rule` entry.
- **Document-is-the-config vs. codegen**: confirmed via `MappingService`'s eligibility
  check (`has_adapter`) that the one-shot `submitMapping`/`approveMapping` flow is
  disjoint from this ticket's scope — it's gated OFF for any erp_type with a real adapter
  (NetSuite/Odoo already have `ConfigEngineAdapter`), so there's no overlap to resolve.
  **However**: this new document does NOT yet drive live delivery for either ERP. Request
  building still reads the static `builtin_profiles/*.json` via `BuiltinProfileRepository`,
  and live order-status reconciliation runs through the wholly separate, hand-written
  `STATUS_MAPPERS` dict in `domain/status_mapping.py` — `Profile.status_rules`/
  `status.evaluate()` (the thing `type_document` also reuses) turned out to have **no
  live call site at all today**, in either the old or the new engine. So "the document IS
  the config" is the right direction and nothing blocks it structurally, but actually
  regenerating a live `Profile` from an edited Field Mapping document (tree surgery over
  `operations[...].body`/`query`/`args`), and rewiring `reconcile.py` to read
  `status_rules` from this document instead of `STATUS_MAPPERS`, is real, separate,
  cross-cutting follow-up work — not attempted here (too large and too risky to bundle
  into this ticket; `reconcile.py`'s status mapping is an already-working production path).

**What's covered**: versioned/diffed/approvable document with the six named checks;
`condition` transform + missing-value policy, functional not cosmetic; connection-level
override precedence for field mappings AND status rules, enforced server-side
(`TypeDocumentService._merge`/`get_merged_fields`/`get_merged_status_rules`); live test +
saved-example replay + status-rule trial, all sharing the real evaluation path; Postgres
repos (migration applied and round-tripped against a real `postgres` container in this
session) plus in-memory ones wired into both `composition.py` profiles.

**What's deliberately cut, reported rather than silently skipped**: read-direction field
mappings (extract trees are JMESPath, a different shape — not attempted); `RetryPolicy`
is stored but nothing reads it anywhere in the codebase yet, so it changes no behavior;
the UI's nested `ConditionGroup` for status rules is only supported when it's a single
`all`-group of `any_of` leaf conditions (anything richer is rejected by the schema check,
not silently flattened); and, as above, neither Field Mapping nor Status Rules edits
reach live delivery/reconciliation yet.

## Related

- [BE-02](BE-02-assistant-real-nlu.md) — the assistant's NLU gap; this ticket is the data
  model that assistant would actually be editing.
- [FE-01](../frontend/FE-01-field-mapping-source-picker.md) — the source-field picker this
  unblocks.
- [BE-12](BE-12-connection-health-and-detail.md) — the Request Tester (`ui/src/data/tester`)
  and dry-run gaps, which also trace back to this same POC engine.
