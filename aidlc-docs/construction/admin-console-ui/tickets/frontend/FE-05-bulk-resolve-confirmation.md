---
id: FE-05
title: Bulk conflict resolutions have no confirmation step
category: Frontend
severity: High
source: UX Audit §7
status: Closed (commit 4228a81)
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

## Resolution (2026-12-25)

`ResolveForm` in `ui/src/features/conflicts/GroupDetail.tsx` now routes any `resolve`-kind
choice through a confirm `Dialog` (`ConfirmResolveDialog`) whenever the group's
`orderCount` is above `CONFIRM_ABOVE_ORDERS`. The dialog's title names the exact action
(e.g. "Reject 128 orders?"), its description states the order count and that the action
can't be undone, and its body repeats the choice's own consequence text before the user
confirms or backs out with "Keep reviewing" — mirroring the shape of the Connect wizard's
"Cancel setup" dialog in `ui/src/features/setup/connections/wizard/ConnectWizardPage.tsx`
(same `Dialog`, same `Cluster` of a primary action + a plain "keep going" button). `Dialog`
itself is reused unchanged, per PL-02.

**Threshold chosen: `orderCount > 1`.** The single-order case already carries its
consequence inline in the choice's own `effect` text ("This can't be undone") and stays a
one-click flow, same as before this ticket. As soon more than one order is affected, the
blast radius of one click multiplies with every order in the group — exactly what the
audit's 128-order case demonstrated — so any group with 2 or more orders now requires the
explicit confirm step, regardless of how "bulk" 2 vs. 128 feels. `wait`/`approval` choices
(e.g. "Keep waiting", "Ask for approval", "Match product") are untouched: they don't commit
anything irreversible on the spot, so they keep their original one-click behavior at any
order count — only `kind: "resolve"` choices are gated.

No change to `ui/src/data/conflicts/fixtures.ts` or `ui/src/data/conflicts/api.ts`: the
confirm step sits entirely client-side in front of the existing `conflictsApi.resolve`
call (the same mutation, fixture or real GraphQL `bulkResolveConflicts`/
`bulkRetryConflicts` per BE-06/BE-22), so both data sources get the confirmation for free.

Tests added in `ui/src/features/conflicts/GroupDetail.confirm.test.tsx`:
- the dialog appears above the threshold, naming the order count and "can't be undone"
- confirming in the dialog actually resolves the group (status moves to "Resolved")
- "Keep reviewing" backs out without resolving anything
- a single-order resolve (`odoo`, 1 order) commits immediately with no dialog, as before
