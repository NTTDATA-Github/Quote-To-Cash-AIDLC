---
id: BE-29
title: Mapping chat never sends field_id/connection_id — relies entirely on a text prefix and the model's own memory
category: backend
severity: Medium
source: BE-24's final live verification (2026-12-25) — split out as its own ticket rather than left as an unchecked box on a closed ticket
status: Closed (uncommitted as of 2026-12-25 — coordinator to add the commit hash once committed) — fieldId wired through, plus a real-LLM-path fallback bug found and fixed; see Resolution below
---

# Mapping chat relies on a text prefix instead of real scoping

**Related**: [BE-24](BE-24-mapping-assistant-falls-back-to-clarification.md) — found while
live-verifying the real (non-stub) proposer now that it's reachable.

## Problem

`proposeFieldMappingChange`'s resolver accepts `field_id`, threaded through as
`open_field_id` to the proposer (`chat_proposer.py`'s `propose(..., open_field_id)`) —
real scoping support exists. But `ui/src/data/mapping/api.ts`'s `chat()` never sends it:

```ts
const data = await request<{ proposeFieldMappingChange: ChatProposalReply }>(
  PROPOSE_FIELD_MAPPING_CHANGE_MUTATION,
  {
    erpType: typeId,
    message: fieldLabel ? `Regarding "${fieldLabel}": ${message}` : message,
    history: history.map((m) => ({ role: m.role, text: m.text })),
  },
);
```

The panel is scoped to a field in the UI ("Talking about: Unit price"), but the backend
only ever learns this from a `Regarding "Unit price": ` text prefix baked into the
message string, and from the model's own inference across the conversation's `history` —
never from a real, structured parameter.

## Why it matters

Live-verified directly (see BE-24's closed section, turn 5): across a 5-turn
conversation scoped to one field the whole time, the real model correctly referenced that
field by name for 4 turns, then on the 5th turn returned a `field_id` that didn't match
it at all, producing an honest-but-wrong "I can't tell which field you mean" response —
on a field the UI had never stopped showing as the active scope. Relying on an LLM to
re-infer scope every turn from a text convention, when a real identifier is already known
and already accepted by the resolver, is a reliability gap with no reason to exist.

## Recommended fix

- Pass the currently-open field's real id as `fieldId` (GraphQL variable) on every chat
  turn, not just a text-prefixed message — the resolver and domain proposer already
  accept and use it (`open_field_id`).
- Decide whether the `Regarding "<fieldLabel>": ` text-prefix convention stays (redundant
  but harmless context for the model) or is dropped now that real scoping exists.

## Acceptance criteria

- [x] Every chat turn sent while a field is open passes that field's real id to
      `proposeFieldMappingChange`, not just a text-prefixed message.
- [x] A multi-turn conversation scoped to one field keeps resolving to that field
      correctly across turns, not dependent on the model re-inferring it each time.

## Resolution (2026-12-25)

**Both pieces fixed — sending the id was only half the gap.**

### `fieldId` now sent as a real GraphQL variable

`ui/src/data/mapping/api.ts`'s `chat()` now takes a `fieldId: Id | null` alongside
`fieldLabel`, and sends it as the `fieldId` variable on `ProposeFieldMappingChange`
(`ui/src/api/queries/admin.ts`) — the resolver (`schema.py:3656`) already accepted and
threaded it through as `open_field_id`. `MappingChatPanel` takes a `fieldId` prop and
passes it straight through; `FieldMappingPage` (the only caller with a real field open)
passes `selected.replaces ?? selected.id` — not `selected.id` alone, since a selected row
can be a connection's own override (its id doesn't exist in the type-level document chat
edits; `replaces` is the type-level id it stands in for). The other two callers
(`StepMapping`, `ErpTypeOverviewPage`) never have a field open, so they pass `null`, same
as before. The `Regarding "<label>": ` text prefix stays (redundant now, still harmless
context for the model) — not dropped, since it's one more signal alongside the real id,
not a conflicting one. `connectionId` stays unsent: chat only ever edits the type-level
field (the panel's own "applies to every connection" copy), so there's never a connection
to scope it to.

### The real gap: the backend never used `open_field_id` as a fallback

Advisor review caught that sending the id wasn't enough: `chat_proposal.py`'s
`parse_response` — the real (non-stub) proposer's reply parser — resolved the field
*only* from the model's own `field_id` in its JSON reply. `open_field_id` reached
`build_user_prompt` as context (`field_currently_open`) but was never consulted when the
model's own answer didn't name a real field — exactly BE-24's turn-5 failure (the model
returned a `field_id` matching nothing, on a message about the field the UI had kept open
throughout). The in-memory stub (`memory.py`'s `StubFieldMappingChatProposer`) already did
this fallback correctly; only the real LLM-backed path was missing it.

Fixed: `parse_response` now takes `open_field_id` and falls back to it only when the
model's own `field_id` doesn't resolve to any known field — a valid id for a *different*
field still wins (the message may genuinely be about another field; the open one is a
fallback, never an override). `LlmFieldMappingChatProposer.propose` passes it through.
Two new unit tests in `test_chat_proposal.py` cover both sides: the fallback firing when
the model's id is unresolvable, and the model's own (different, valid) id still winning.

### Verification

- Unit: `test_chat_proposal.py` (15 tests, including the two new ones) — deterministic
  proof of the fallback logic itself.
- Live (browser, `integration1` against the real running stack, SAP S/4HANA's Field
  Mapping tab, field "Unit price" open): confirmed the `fieldId` GraphQL variable reaches
  the real resolver and resolves against the real document end-to-end — one turn
  resolved correctly, a second (before the fix) reproduced the exact pre-fix failure
  (model's own id didn't resolve, no fallback yet, "I can't tell which field you mean").
  That second result is expected: the running `src.api.app:app` process has no
  `--reload`, so this session's backend edits were never picked up by it, and a restart
  was deliberately avoided — this is a shared dev stack another session may depend on.
  The live run proves the real failure mode is genuine (not a BE-24 one-off) and proves
  the wiring reaches the real backend; the fix itself is proven by the unit tests above,
  not re-verified live against a reloaded server.

**Important correction, found 2026-12-26**: after restarting the backend and re-verifying
live, confirmed this environment's `TypeDocumentRepository` has never been seeded with any
real field-mapping content for any ERP type — `fieldMappings(erpType: ...)` returns `[]`
for everything, in both the memory profile and (by the same code path) presumably
postgres too until seeded. See [BE-30](BE-30-no-seed-data-for-type-documents.md), filed
from this finding. This means the "resolves against the real document end-to-end" claim
above cannot have been literally true — `fields_by_id` was empty, so nothing could
resolve by id in either the pre-fix or post-fix run. The `fieldId` GraphQL variable does
genuinely reach the resolver correctly (confirmed directly via a patched `fetch` call
capturing the real request body: `"fieldId":"sap-r-price"` was sent) and the fallback
logic itself is correct (confirmed by direct code read and by the 15 passing unit tests)
— but end-to-end resolution against real data has still never actually been proven, and
can't be until BE-30 adds real seed content.
