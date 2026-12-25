---
id: DS-05
title: Conflicts' Type/Assigned/Status filters show no visible label
category: Design
severity: Low
source: UX Audit §24
status: Closed (commit 4181d45)
---

# Conflicts' Type/Assigned/Status filters show no visible label

**Page/component**: Conflicts filter row — `ui/src/features/conflicts/ConflictsPage.tsx:61-115`

## Problem
All four filters (Type, Subsidiary, Assigned, Status) have an `aria-label`, so a screen reader announces them correctly. But visually, only Subsidiary has a printed `<label>` above it — the other three show only their current selection ("All types," "Anyone," "Open and in review") with nothing on screen to say what each one filters by.

## Why it matters
This is a sighted-user consistency gap, not a screen-reader one — the Subsidiary filter already shows the right pattern right next to the other three, so the inconsistency is visible on the same row.

## Recommended fix
Give Type, Assigned, and Status the same visible `<label>` treatment Subsidiary already has.

## Acceptance criteria
- [ ] All four Conflicts filters show a visible, consistent label above the control
- [ ] No change to the existing `aria-label` values

## Resolution (2026-12-24)

Conflicts' Type/Assigned/Status filters get the same visible label Subsidiary already had. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
