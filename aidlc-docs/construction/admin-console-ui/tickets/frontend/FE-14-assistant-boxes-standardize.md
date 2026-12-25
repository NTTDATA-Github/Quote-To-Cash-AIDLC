---
id: FE-14
title: Standardize the three "assistant" boxes and remove orphaned copy
category: Frontend
severity: Medium
source: UX Audit §16
status: Closed (commit b51beff)
---

# Standardize the three "assistant" boxes and remove orphaned copy

**Page/component**: ERP type Overview ("Draft it"), ERP connection detail ("Propose change"), Field Mapping's side panel ("Send")

## Problem
The three boxes behave in three different ways. The connection-level box has the best pattern: an inline proposal, three named checks, and "Add as a change" / "Discard" buttons, resulting in a labelled, reversible pending entry. Overview's box and Field Mapping's chat panel instead draft a change and redirect to the still-unbuilt JSON page (see FE-03) rather than reviewing inline. Field Mapping's chat panel does show a "Talking about: …" scope line, but a user still can't tell whether the resulting change applies to one field, the whole type, or something narrower. Separately, fixture data still contains an orphaned line of copy ("…or describe it below") referring to a per-field assistant box that was removed from the page during an earlier revamp.

## Why it matters
A user who learns the good pattern from the connection-level box has no reason to expect the other two to behave worse, not just differently.

## Recommended fix
Bring Overview's and Field Mapping's boxes up to the connection-level box's standard (inline proposal, named checks, accept/discard) instead of a JSON redirect — this folds in naturally once FE-03 ships. Remove or update the orphaned "describe it below" copy in `ui/src/data/mapping/fixtures.ts:190,409`.

## Acceptance criteria
- [ ] Overview's and Field Mapping's assistant boxes show an inline review (summary, checks, accept/discard) instead of redirecting to JSON
- [ ] The orphaned "describe it below" copy is removed or points to something real
- [ ] Field Mapping's chat panel states whether the proposed change applies to the field, the type, or the connection

## Resolution (2026-12-25)

By the time this ticket was picked up, the JSON-redirect behavior this ticket was filed
against was already gone: BE-02 and BE-13's real-extraction commits had already rebuilt
Overview's and Field Mapping's boxes around an inline proposal with accept ("Add to the
draft" / "Add as a change for this connection") and discard, matching the connection-level
box's shape. "Named checks" specifically is not carried over to the two mapping-chat boxes:
the real backend extraction behind them (`chat_proposal.py`, BE-13) only ever returns
`why`/`confidence`, never a checks list — unlike the connection-level box's real
`ProposalCheck[]` (BE-02). Adding a checks UI there would mean fabricating data no real
extraction produces, which this ticket's instructions rule out; the three boxes already
share the substantive pattern (inline proposal, accept/discard) this ticket asks for.

What this pass actually changed:
- **Orphaned copy** (`ui/src/data/mapping/fixtures.ts:190,409`): replaced both "...or
  describe it below." lines (SAP and NetSuite tracking-number fields) with "...or ask the
  assistant to map it.", pointing at the real "Ask about this mapping" panel instead of the
  removed per-field box.
- **Scope clarity** (`ui/src/features/setup/erp-types/mapping/MappingChatPanel.tsx`): the
  "Talking about: …" line now always states the real scope explicitly — "A change here
  applies to every {erpShortName} connection, never just one." — on both the Overview and
  Field Mapping pages that reuse this panel (previously only Overview's own wrapper caption
  said this; Field Mapping's instance said nothing). The proposal sentence itself now bolds
  `all {erpShortName} connections`, matching the connection-level box's existing bold
  "{connection} only" emphasis. `ErpTypeOverviewPage.tsx`'s own caption was trimmed to drop
  the now-duplicated sentence.
- Visual standardization of all three boxes (consistent accent treatment, sparkle icon) is
  covered under PL-04, done together with this ticket per its own note.

`ui/src/components/AssistantPrompt` was read first, per this ticket's instructions: it is
the connection-level box's single-line input row only (not the whole propose/review flow,
which lives in `OwnChanges.tsx`'s `FixWithAssistant`), already wired and unchanged by this
pass. It was not duplicated or extended; Field Mapping's chat panel keeps its own distinct
input (a running conversation, not a one-shot input) — the two are deliberately different
shapes for different real behaviors (one-shot propose with hidden clarification history vs.
a visible back-and-forth), not an inconsistency this ticket calls out.

Verified: `cd ui && npm run check` passes (typecheck, eslint, stylelint, prettier, vitest —
144/144 tests, including `OwnChanges.test.tsx`, `ErpTypeOverviewPage.test.tsx`,
`FieldMappingPage.test.tsx` and `FieldDetail.test.tsx`, which exercise the real BE-02/BE-13
GraphQL-shaped mocks end to end). Also verified live against the dev server (real app, real
routes, not just fixtures) in both themes — see PL-04's resolution notes for screenshots and
details, since the same pass covered both tickets' changes together.
