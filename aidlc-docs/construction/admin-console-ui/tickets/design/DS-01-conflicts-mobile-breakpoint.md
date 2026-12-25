---
id: DS-01
title: Conflicts causes table breaks at mobile width
category: Design
severity: Critical
source: UX Audit §1
status: Closed (commit 4181d45)
---

# Conflicts causes table breaks at mobile width

**Page/component**: Conflicts (`/conflicts`) causes table — `ui/src/features/conflicts/Conflicts.module.css:114`

## Problem
The causes table has one fixed `grid-template-columns` rule and no `@media` query. Between 640px and 480px wide, column headers start overlapping into garbled text ("PROBLEM" + "ORDERS" read as "PROBLEMS"), and a row's order count overlaps the wrapped problem title under it. At 375px it's worse, and the Owner column is cut off the edge entirely (not scrollable).

## Why it matters
Conflicts is the screen a user checks first for "what needs attention." Below the break, a reader can't tell which number belongs to which row, and at the narrowest width can't see who owns a cause at all — on the busiest triage page in the app.

## Recommended fix
Add a breakpoint (somewhere between 640 and 480px) that stacks each cause as a card instead of a 5-column grid — the same shape the Orders list already uses successfully at this width. `Mapping.module.css` already has a working example of this pattern (`@media (width <= 820px)`) to follow.

## Acceptance criteria
- [ ] At 480px and 375px, every column's value is legible and attributable to its row with no overlapping text
- [ ] The Owner column is visible at all widths down to 375px, not clipped
- [ ] No horizontal scroll is introduced as a side effect

## Resolution (2026-12-24)

Conflicts' causes table stacks as cards below 640px, with mobile-only micro-labels for order count, severity and owner. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
