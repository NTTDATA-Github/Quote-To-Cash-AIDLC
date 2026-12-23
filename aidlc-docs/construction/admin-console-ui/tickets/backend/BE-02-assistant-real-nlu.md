---
id: BE-02
title: Replace both remaining fake assistant boxes with real extraction (Connections + Overview)
category: Backend
severity: Medium
source: UX Audit §16; expanded after BE-13 closed and the same bug was found on a sibling page
status: Closed (commit 6147d28)
---

# Replace both remaining fake assistant boxes with real extraction

## Closed

Both boxes now call real extraction, following BE-13's exact shape. Overview reuses
BE-13's type-level propose/apply mutations directly; Connections got a new, parallel
instance-level module (`connection_override_proposal.py`/`connection_override_proposer.py`)
scoped to fields already mapped for the connection. Along the way, fixed a pre-existing
BE-13 bug where the stale-version guard always compared the document to itself. Verified
independently: full backend suite (637 passed/6 skipped), ruff/import-linter clean, tsc
clean, vitest (79/89, the 10 `OrdersPage.test.tsx` failures pre-existing/unrelated), and
live in-browser verification of both boxes against a real running backend (structured
proposal → accept → confirmed the real write via GraphQL).

**Related**: [FE-14](../frontend/FE-14-assistant-boxes-standardize.md) (standardizing the
three assistant boxes' *interaction pattern* — inline review vs. JSON redirect; doesn't
touch extraction). [BE-13](BE-13-mapping-chat-real-extraction.md) (closed) — the Field
Mapping chat panel's real extraction is already built and proven against real Azure
Foundry; this ticket is the same job for the other two boxes, reusing that pattern where
the domain allows it, not rebuilding a third LLM integration from scratch.

## Problem

Of this product's three "describe a change in your own words" assistant boxes, only
Field Mapping's is real (BE-13). The other two are both fake, verified by reading the
code directly:

1. **Connection-level assistant** (`ui/src/data/connections/api.ts`, `propose()`,
   ~line 118). A hardcoded client-side regex: a 3-entry keyword list
   (`ShippingCondition`/`DeliveryPriority`/`IncotermsClassification`) plus a regex
   requiring the literal word "send" followed by a value at the end of the sentence. A
   reasonably-phrased real request ("SAP keeps rejecting orders with no cost center," no
   explicit value named) fails with "The assistant couldn't tell which field and value to
   send" — not because the request was unreasonable, but because the mock can't handle
   most natural phrasing. Its "checks" are also hardcoded `true` (`"14 of 14 examples
   pass"` always passes, regardless of the proposed change). No backend call at all —
   this runs entirely in the frontend fixture layer.
2. **ERP type Overview's "Describe a change" box** (`ErpTypeOverviewPage.tsx` →
   `api.draftErpTypeChange`, `ui/src/data/api.ts` ~line 104). This is the *exact same bug
   BE-13 just removed from Field Mapping*, verbatim, on a sibling page:
   ```ts
   explanation: `Drafted from: "${request}". Review the change on the JSON (advanced) tab before it goes into the draft.`,
   ```
   It echoes the request into a template and points at the same still-unbuilt JSON tab
   (FE-03). Nothing is extracted, nothing is proposed, nothing is checked.

## Why it matters

The connection-level box has the best *interaction* pattern of the three (inline
proposal, named checks, accept/discard — see FE-14), but the "understanding" behind it is
make-believe. Overview's box doesn't even have that — it's the fake BE-13 just proved is
unacceptable, still live one page over. Closing BE-13 alone leaves two-thirds of the "chat
with the app" surface fake, which is worse than if none of it were built: a user can't
tell which box is real without testing each one by hand (as was done here).

## Recommended fix

For both boxes, follow BE-13's now-proven shape: a framework-free domain module (prompt-
building + strict response-parsing, never free text) paired with an LLM-backed proposer
wired through the same `_llm_client(settings, secrets)` factory (ADR-0023) — not a new
integration pattern, and not a third copy of the retry/backoff logic.

- **Connections**: the target domain here is a connection's own settings/overrides, not a
  `FieldMapping` — this needs its own prompt (what fields/values this connection type
  actually accepts) and its own structured output shape, not a literal reuse of BE-13's
  `ChatProposalReply`. Replace the fixture-only `propose()` with a real backend mutation;
  keep its existing inline-review UI (don't regress the one box with the right pattern).
  Replace the hardcoded `"14 of 14 examples pass"` check with whatever real validation
  this connection's examples actually support — or drop the check if nothing real backs
  it yet, rather than keep asserting a result that was never computed.
- **Overview**: same treatment as BE-13 gave Field Mapping — real structured proposal,
  explicit accept/discard, no more JSON-tab redirect. Decide whether "a change at the
  type level" is a genuinely different shape from Field Mapping's single-field change
  (it likely is — Overview's examples talk about cross-cutting rules like "cut PO numbers
  to 20 characters," not one field's transform) before assuming BE-13's domain module can
  just be imported as-is.
- Either box finding it can't confidently resolve a request should say so plainly and ask
  a clarifying question — same bar BE-13 set, not a silent fallback or a fabricated
  change.

## Acceptance criteria

- [ ] A reasonably-phrased connection-level request (naming a field and a problem,
      without the literal word "send" or an exact keyword match) is correctly understood,
      not rejected for not matching the old keyword list.
- [ ] The connection-level box's checks reflect something real, or are removed — not
      hardcoded to always pass.
- [ ] Overview's "Describe a change" box no longer echoes the request into a template or
      redirects to the JSON tab; it produces a structured, reviewable proposal with
      explicit accept/discard, same bar as Field Mapping's chat (BE-13).
- [ ] Both boxes' fallback/clarification path only triggers on genuine ambiguity, not
      whenever the request doesn't match an old hardcoded pattern.
