---
id: FE-15
title: Field Mapping filter change leaves a stale field selected
category: Frontend
severity: Medium
source: UX Audit §17
status: Closed (commit 4181d45)
---

# Field Mapping filter change leaves a stale field selected

**Page/component**: Setup → ERP types → Field mapping, "Show" filter — `FieldMappingPage.tsx`, `MappingList.tsx`

## Problem
With "Unit price" selected, switching "Show" to a narrower filter (e.g. "Not filled yet · 1") correctly narrows the list, but the detail pane keeps showing the old field — one no longer in the filtered list — until the user clicks the one remaining row.

## Why it matters
The screen briefly shows two contradictory things — a list saying there's 1 field, a detail pane showing a different one — which reads as the filter not having worked.

## Recommended fix
When the active filter no longer includes the selected field, auto-select the first field in the new list, or clear to the page's existing empty state.

## Acceptance criteria
- [ ] Changing the "Show" filter never leaves the detail pane showing a field absent from the filtered list

## Resolution (2026-12-24)

Changing Field Mapping's Show filter past the selected field falls back to the filtered list's own first row. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
