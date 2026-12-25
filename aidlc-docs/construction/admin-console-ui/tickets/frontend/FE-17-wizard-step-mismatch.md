---
id: FE-17
title: Wizard lets you continue past unmatched products, then blocks go-live for it
category: Frontend
severity: Medium
source: UX Audit §19
status: Closed (commit 074cb67)
---

# Wizard lets you continue past unmatched products, then blocks go-live for it

**Page/component**: Connect-an-ERP wizard, Step 6 "Match portal products to your codes" and Step 7 "Test and go live"

## Problem
Step 6 allows "Continue" with all sample products unmatched, and its own caption reads "You can add more matches any time" — wording that reads as reassurance this is optional. Step 7 then runs a real test-order simulation and reports the same gap as a **Failed** check, correctly disabling "Go live" until it's fixed — but with no warning on Step 6 that this would happen.

## Why it matters
Step 6's own copy tells the user this can wait; Step 7 then treats the exact same gap as a hard blocker one screen later, with nothing connecting the two.

## Recommended fix
Either have Step 6 warn inline that an unmatched product will block go-live, or soften Step 7's framing to match Step 6's "add any time" promise (e.g. allow going live and holding orders for unmatched products, consistent with what Step 6 already says happens for a later new product). This is a product decision between the two options as much as an implementation one.

## Acceptance criteria
- [ ] Step 6 either warns that unmatched products will block go-live, or the go-live logic is changed to match its "any time" promise — pick one and make the two steps consistent

## Resolution (2026-12-24)

Resolved by construction: FE-20 removed Step 6 "Match portal products to your codes"
entirely (BE-11/BE-16's "no product catalog, ever" decision), and with it the "unmatched
products" check that `realDryRun`/Step 7 used to raise. There is no longer a step that
promises "you can add more matches any time" and a later step that contradicts it — the
promise and the contradiction are both gone, not just the warning.

Checked the rest of the wizard for the same pattern (a step that lets you continue with a
gap it calls optional/deferrable, followed by a later hard block for the same gap) and
found none:
- Step 3 (sign-in) cannot be left without a successful test — `signInSchema`'s
  `secretSaved` field is a hard `refine`, with the exact message
  ("Save and test sign-in before you continue.") that Step 7's dry run would otherwise
  raise. No soft promise exists to contradict.
- Step 4 (subsidiaries) requires at least one valid row before `toSubsidiariesPatch` can
  run — `subsidiariesSchema` validates every code against the picked ERP type inline, on
  this step, not deferred to Step 7.

No further change was needed beyond FE-20's removal.
