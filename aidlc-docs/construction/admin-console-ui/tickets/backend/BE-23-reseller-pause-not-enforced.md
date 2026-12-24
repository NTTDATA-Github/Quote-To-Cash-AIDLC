---
id: BE-23
title: "Reseller \"paused\" status is cosmetic — nothing in dispatch or order submission enforces it"
category: backend
severity: Medium
source: flagged by BE-10's session while closing reseller status/contactEmail/event_types
---

## Area

`Reseller.status` (`src/modules/reference/tenancy/domain/models.py`, added by BE-10) vs.
`WebhookDispatchService`, order submission, and binding logic.

## Problem

BE-10 added `pauseReseller`/`resumeReseller` and a stored `status` field, matching the
acceptance criterion "`ResellerType` exposes status." But unlike `ErpInstance` pausing
(which really blocks ERP delivery — `pauseErpInstance` is read by the delivery path, not
just displayed), `Reseller.status` is set and read *only* by the two mutations that toggle
it. Nothing in `WebhookDispatchService`, order submission, or binding/lookup logic checks
whether a reseller is paused.

Meanwhile the UI's own copy already implies real enforcement: the resellers list shows an
"Orders paused" badge, and the detail header's button is literally labeled "Pause
orders"/"Resume orders" — both read as if pausing a reseller stops something from
happening, when today it only flips a label.

## Why it matters

An operator who pauses a reseller expecting it to actually hold their orders (the same
mental model `pauseErpInstance` already trained them to have) gets silently no such
protection. This is a correctness gap with a confusing UI, not just missing polish.

## Recommended fix

Decide which of two things "pause" should mean here, then build or soften accordingly:
- **Real enforcement**: `submitOrder` (and/or `issueQuote`) checks the reseller's status
  and refuses when paused, the same way an ERP-instance-level check already gates on
  `ErpInstance` pausing. Likely the smaller, more consistent fix given the precedent
  already exists for connections.
- **Soften the copy instead**, if "paused" is meant as an informational/tracking label
  only (e.g. "we've told this reseller to hold off," enforced by the reseller themselves,
  not the system) — rename the badge/button to something that doesn't promise an effect
  the backend doesn't have.

## Acceptance criteria

- [ ] Decision recorded on whether reseller pausing should block order submission.
- [ ] If yes: `submitOrder`/`issueQuote` refuse (or queue) against a paused reseller, with
      a test proving it.
- [ ] If no: the UI's badge/button copy no longer implies an effect that doesn't exist.
