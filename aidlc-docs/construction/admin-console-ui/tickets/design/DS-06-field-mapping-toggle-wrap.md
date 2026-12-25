---
id: DS-06
title: Field Mapping's Direction toggle wraps badly at mobile width
category: Design
severity: Low
source: UX Audit, "What's already working well" note
status: Closed (commit 4181d45)
---

# Field Mapping's Direction toggle wraps badly at mobile width

**Page/component**: Setup → ERP types → Field mapping, Direction toggle ("What we put into SAP" / "What we read back from SAP")

## Problem
At 375px, Field Mapping's field list and tabs reflow cleanly, but the Direction toggle stays two boxes side by side instead of stacking, so its text wraps awkwardly across two lines in each box — a smaller version of the Conflicts mobile breakage (DS-01).

## Why it matters
It's a visible rough edge on an otherwise well-adapted mobile screen, and an easy one to miss since the rest of the page looks fine.

## Recommended fix
Stack the two toggle options vertically below a width breakpoint, matching the pattern already used elsewhere on this page.

## Acceptance criteria
- [ ] At 375px, the Direction toggle's two options stack instead of wrapping mid-word

## Resolution (2026-12-24)

Field Mapping's Direction toggle stacks vertically below 480px. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
