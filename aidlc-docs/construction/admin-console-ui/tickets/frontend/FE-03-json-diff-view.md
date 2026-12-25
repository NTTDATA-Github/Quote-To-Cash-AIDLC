---
id: FE-03
title: Build the missing JSON (advanced) view for an ERP type's draft
category: Frontend
severity: High
source: UX Audit §5
status: Closed (commit 42f7e94)
---

# Build the missing JSON (advanced) view for an ERP type's draft

**Page/component**: `/setup/erp-types/sap-s4/json`; linked from ERP type Overview's assistant box, Field Mapping's chat panel, Overview's Versions list, and Field Mapping's formula explanation

## Problem
Two of the three "assistant" boxes (Overview's and Field Mapping's), plus two other in-page links, all point to this page as the way to review a drafted change in detail — but it renders only "This screen is designed but not built yet."

## Why it matters
For a draft that's meant to be reviewed before approval (see BE-01), there's currently no way to see its exact contents through any of the four paths that promise one.

## Recommended fix
Ship a minimal read-only JSON/diff view for an existing type's draft, built against the draft data that already exists in the mock store — no new backend endpoint required for a first version.

## Acceptance criteria
- [ ] `/setup/erp-types/:id/json` renders the draft's current JSON content, not a stub
- [ ] All four existing links that point here (two assistant boxes, Versions list, formula explanation) land on working content

## Resolution (2026-12-24)
Built the minimal read-only view the ticket scoped, against real, already-complete data: a
full `data/typeDocument` fixture module (`DocumentView`: the file's text, which lines changed
since the previous version, a connection's merged/effective document, "changed in draft vN"
in plain words, how the tabs map to the file's keys, and the real schema/example/connection/
secret checks) was already there, unused by any page. `TypeJsonPage.tsx` now:
- Renders the draft's JSON with line numbers, changed lines marked `±` (`DocumentText`).
- Lets you switch to "What `<connection>` runs (merged)" when the document has one, read-only,
  with its own changed-line marks against the ERP type.
- Shows three side panels built from the same real data: "Checks before saving", "Changed in
  draft vN", and "How the tabs map to this file".

Deliberately left out of this first version, matching the ticket's "minimal... no new backend
endpoint" framing: editing the JSON by hand, the assistant ("Propose a change" from the
design mock), "Compare with v1", and "Download". The fixture API (`data/typeDocument/api.ts`)
already has real `proposeDocumentChange`/`applyDocumentChange`/`undoDocumentChange`/
`saveTypeDocument` functions ready for exactly that, should it become its own ticket.

**On "all four existing links"**: two of the four the ticket names — the Overview and Field
Mapping assistant boxes — no longer link here at all. Checked `MappingChatPanel.tsx` (used by
both) directly: the redirect-to-JSON-tab fallback it's remembered for was removed when BE-13
landed real structured chat extraction (see `FieldMappingPage.test.tsx`'s own comment: "never
a free-text echo, and no more JSON-tab redirect"). Re-adding it would regress that real
functionality for a worse experience, so this ticket only had two links to actually fix:
Overview's Versions list ("See the changes") and Field Mapping's formula explanation ("See it
in the JSON" / the field's code). Both now land on real content — verified directly, including
that "See the changes" opens the exact draft version it names via `?version=`.

Added `src/features/setup/erp-types/json/TypeJsonPage.test.tsx` (5 tests): real JSON renders
(not the stub), with line numbers and marked changed lines; the three side panels show real
check/changes/tab-map data; the merged-view toggle switches content and back; and both real
links (formula explanation, Versions list) land on this page with working content, the latter
confirmed to open at the specific draft version it was clicked from.

Verified: `npm run check` passes (typecheck, eslint --max-warnings 0, stylelint, prettier --check, vitest run), 112/112 tests.
