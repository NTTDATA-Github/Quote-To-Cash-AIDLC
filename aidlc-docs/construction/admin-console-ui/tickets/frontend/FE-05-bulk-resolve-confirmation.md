---
id: FE-05
title: Bulk conflict resolutions have no confirmation step
category: Frontend
severity: High
source: UX Audit §7
---

# Bulk conflict resolutions have no confirmation step

**Page/component**: Conflicts detail panel, "What do you want to do?" — `ui/src/features/conflicts/GroupDetail.tsx`, data in `ui/src/data/conflicts/fixtures.ts:159-173`

## Problem
Resolving a cause affecting many orders (confirmed live with a 128-order cause) is a two-step flow — pick a radio option, then press the resolve button — but neither step actually confirms anything: the resolve button commits immediately on the first press, with no stated consequence beforehand and no undo afterward. The single-order version of this same flow already carries the words "This can't be undone," so the team recognises the risk; the bulk version just doesn't scale that caution with the order count.

## Why it matters
This flow tells a reseller, potentially over a hundred times at once, that an item isn't available, with nothing warning that it's final.

## Recommended fix
Add a confirm step scaled to severity — require a second press above some order-count threshold, or route the resolve button through the app's existing `Dialog` component with plain-language consequence copy, matching the pattern already used by the wizard's "Cancel setup."

## Acceptance criteria
- [ ] Resolving a cause above a defined order-count threshold requires an explicit confirmation step stating the consequence
- [ ] The confirmation copy names the number of orders affected and that the action can't be undone
