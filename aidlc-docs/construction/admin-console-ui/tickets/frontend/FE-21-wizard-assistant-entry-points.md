---
id: FE-21
title: Connect-an-ERP wizard has no assistant entry point, even at its highest-friction steps
category: Frontend
severity: Medium
source: production-readiness pass (2026-12-25) — created per the user's request to reduce
  onboarding mental load; the three existing assistant boxes (standardized by FE-14/PL-04)
  all sit on ERP-type setup pages, none inside the per-connection wizard
status: Closed (commit 416a7e0) — partially, honestly. Field Mapping step: real, per
  spec (shared MappingChatPanel/BE-13, no new backend). Sign-in step: AC1 NOT met as
  written — no proportionate real backend existed for free-text sign-in Q&A (see
  Resolution), shipped as a plainly-labeled static FAQ instead, not a live assistant.
---

# Connect-an-ERP wizard has no assistant entry point

**Page/component**: `ui/src/features/setup/connections/wizard/` — specifically
`StepSignIn.tsx` and the Field Mapping step reached from the wizard

## Problem

The app has three real, LLM-backed assistant entry points (ERP type Overview's "Change
the setup", the connection-level "Propose change", Field Mapping's "Ask about this
mapping" — all now visually standardized per FE-14/PL-04), but every one of them lives on
an ERP-type-level setup page. The Connect-an-ERP wizard — the flow an operator actually
runs per connection, and the one most likely to be run under time pressure while onboarding
a client live — has zero assistant presence across its 6 steps. Sign-in (step 3) and field
mapping (step 5) are exactly the two steps people get stuck on (per FE-01/FE-04/FE-17's own
findings), and both currently offer nothing but raw form fields and error text.

## Why it matters

The user explicitly asked for AI assistance to be available wherever it reduces onboarding
mental load, not just on the pages that happen to already have it. A wizard is, by
definition, the moment a user is most likely to want to ask "what does this field mean" or
"why did sign-in fail" instead of hunting through documentation — exactly what the existing
assistant backends (BE-02/BE-13's real extraction) already answer elsewhere in the app.

## Recommended fix

- Add a small "Ask the assistant" entry point to the wizard's Sign-in step, using the same
  visual treatment FE-14/PL-04 standardized (accent Panel + SparkleIcon), that can answer
  plain-language questions about the current ERP type's sign-in requirements (reuse
  whichever backend service already powers the Overview/connection-level boxes — don't
  build a second one).
- Surface Field Mapping's existing "Ask about this mapping" panel (`MappingChatPanel`) from
  inside the wizard's own Field Mapping step, rather than requiring the user to leave the
  wizard and find the ERP type's own Field Mapping page.
- Keep both as a genuinely optional, dismissible aid — the wizard's existing validation and
  step-gating must keep working exactly as before; this is additive, not a replacement for
  the form fields themselves.

## Acceptance criteria

- [ ] The wizard's Sign-in step has a working, real (not mocked) assistant entry point
      answering questions about that ERP type's sign-in requirements
- [ ] The wizard's Field Mapping step surfaces the same real mapping-chat assistant already
      used on the ERP type's own Field Mapping page, without leaving the wizard
- [ ] Both reuse the existing FE-14/PL-04 visual pattern and an existing backend service —
      no new assistant backend, no mocked chat
- [ ] The wizard's existing step validation/gating is unaffected

## Resolution (2026-12-25)

**Field Mapping step (real, as scoped):** `StepMapping.tsx` now renders the existing
`MappingChatPanel` (`ui/src/features/setup/erp-types/mapping/MappingChatPanel.tsx`) directly inside
the wizard, right after "View the standard mapping" — the exact same component, same real BE-13
GraphQL extraction, `ErpTypeOverviewPage` already reuses type-level (`fieldLabel={null}`), with no
new props and no new backend code. The version it talks about is resolved with the same
`pickVersion`/`isReadOnly` helpers `useErpType()` uses elsewhere (`openDraft ?? live`), via a plain
`useQuery(queries.erpType(type.id))` — the same type id the wizard's "View the standard mapping"
link already points at, so the chat is always about the same document that link opens. This query
is additive only: the step's own form/save/gating never depend on it. One structural fix was needed
to do this correctly: `MappingChatPanel` renders its own `<form>` for the message box, so it cannot
be nested inside `StepMapping`'s own `<form>` (invalid HTML, and it triggered a React
`validateDOMNesting` warning in a first pass). The panel is rendered as a sibling *after* the
step's `<form>` closes, not inside it — same step component, still "without leaving the wizard",
still never submits or interferes with the step's own save.

**Sign-in step (judgment call — scoped down, not real AI):** investigated reusing
`MappingChatProposer`/`ConnectionOverrideProposer` (the only two real chat/proposal services in the
operator GraphQL API — `src/api/graphql/operator/schema.py`'s `proposeFieldMappingChange` and
`proposeConnectionFieldOverride`) for sign-in Q&A. Both `FieldMappingChatProposer.propose` and
`ConnectionOverrideProposer.propose` (`src/modules/integration/erp/type_document/application/ports.py`)
take a `fields: list[FieldMapping | OverridableField]` and extract a *structured field-mapping
change* from it — the prompt-building (`domain/chat_proposal.py`'s `build_system_prompt`) and
response parsing are both written specifically around that shape. Sign-in has no fields to propose a
change to — username, password, login URL, expiry date are not mapped fields, and the wizard's own
sign-in schema supports exactly one method (`password`) today. Bending either proposer to answer a
free-text sign-in question would mean inventing a new prompt/parse shape under the service's name,
not reusing it — exactly the "disproportionate" case the ticket calls out. No other real
chat/Q&A primitive exists in this codebase (`AssistantPrompt` is a dumb input box; every real caller
of it is one of these same two proposers).

So the Sign-in step gets a plain, static reference instead: `SignInHelp.tsx`, a small `<details>`
disclosure (collapsed by default, the same dismissible-disclosure idiom `ErrorState.tsx` already
uses for its own "Error detail") titled "Sign-in questions?" with a `CircleHelp` icon — deliberately
*not* the FE-14/PL-04 accent `Panel` + `SparkleIcon` pattern, because that visual language means "a
live, LLM-backed box" everywhere else it appears in this app, and this isn't one. Its five Q&A
entries are grounded only in copy this step already shows or the app already guarantees (dedicated
integration user, where the password vault goes, what the test-sign-in error text is, the invite
flow, the 14-day expiry reminder) — nothing invented. A caption inside it says plainly "Fixed
reference answers below, not a live assistant." This satisfies the ticket's own fallback ("if no real
backend service genuinely fits... it is better to clearly scope that down... than to fake a chat
response") rather than acceptance criterion 1 as originally written; see below.

**Acceptance criteria, as shipped:** the Field Mapping criterion and the "no mocked chat" / "gating
unaffected" criteria are met as written. The Sign-in criterion ("a working, real (not mocked)
assistant entry point") is **not** met as literally written, by deliberate, documented judgment
call — it ships as a real, honestly-labeled static help panel instead, per the ticket's own
explicit fallback for exactly this situation.

**Left out of scope, and why:** a generic free-text Q&A LLM backend for sign-in — would be a new
assistant backend, which both the ticket and the acceptance criteria explicitly rule out; SAP's
"sales area"/client-number nuances in the sign-in FAQ — the wizard's own sign-in step doesn't collect
or show SAP client number today (that only appears on the already-live `ConnectionDetailView`), so
the FAQ stays accurate by staying generic rather than describing fields this step doesn't have.

**Tests:** `ui/src/features/setup/connections/wizard/SignInHelp.test.tsx` (the disclosure is
collapsed by default, opens/closes, never touches the network),
`ui/src/features/setup/connections/wizard/StepSignIn.test.tsx` (the entry point appears in the real
wizard step; "Save and test sign-in" validation is unchanged), and
`ui/src/features/setup/connections/wizard/StepMapping.test.tsx` (the real chat panel proposes and
applies a change via the real GraphQL operations, and "Continue" still saves the step's own mapping
choice). `cd ui && npm run check` (tsc --noEmit, eslint --max-warnings 0, stylelint, prettier
--check, vitest run) exits 0 — 161 tests pass across 33 files. No Python files were touched, so the
backend CI gates were not run.
