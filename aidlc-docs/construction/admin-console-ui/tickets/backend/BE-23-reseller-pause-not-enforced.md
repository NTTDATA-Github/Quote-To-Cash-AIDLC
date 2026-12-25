---
id: BE-23
title: "Reseller \"paused\" status is cosmetic — nothing in dispatch or order submission enforces it"
category: backend
severity: Medium
source: flagged by BE-10's session while closing reseller status/contactEmail/event_types
status: Closed (commit 211e14e)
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

## Resolution (2026-12-24)

**Decision: real enforcement** — the smaller, more consistent fix, matching
`pauseErpInstance`'s own precedent. A paused reseller is refused *new* business; an order
already placed before the pause is never touched.

- `QuoteService.require_valid_quote` (`src/modules/sales/quoting/application/service.py`)
  now rejects with a new `ResellerPaused` error (`quoting/domain/errors.py`) once the
  quote's reseller is paused — the single choke point `submitOrder`'s real entry point,
  `QuoteOrderIntake.submit` (`src/composition.py`), already calls before pricing an order
  against a quote. A quote issued while the reseller was active still can't be ordered
  against once they're paused.
- `QuoteService.issue_quote` makes the same check directly (via a shared
  `_reject_if_paused` helper) — an operator can't issue a *new* quote to an already-paused
  reseller either.
- The dependency is a narrow, duck-typed `ResellerStatusReader` protocol
  (`quoting/application/ports.py`, `.get(tenant_id).status`), not a direct import of
  `tenancy`'s `ResellerRepository` — keeps quoting decoupled from tenancy internals, same
  convention `webhooks_outbound`'s `OrderSummaryReader` already uses. It's optional
  (default `None`) at the type level but is always wired in `composition.py` (both the
  memory and postgres profiles already construct a `resellers` repository before
  `QuoteService`), so in practice every real `QuoteService` enforces this.
- `src/api/graphql/operator/schema.py`'s `issueQuote`/`submitOrder` resolvers catch
  `ResellerPaused` alongside their existing domain errors, same `raise Exception(str(e))`
  pattern as every other validation error on these two mutations.
- **Not changed, deliberately**: `WebhookDispatchService` and the binding/lookup helpers
  (`TenancyCustomerDirectory.erp_customer_id_for`, `TenancyBindingQuery.is_bound`) still
  don't check `Reseller.status`. The ticket's "Why it matters"/acceptance-criteria scope is
  specifically new-business enforcement at `submitOrder`/`issueQuote`; pausing a reseller
  is about not accepting new orders from them, not about hiding their binding or silencing
  notifications for orders already in flight — an order placed before the pause still
  needs its webhook/email updates and its ERP customer id to keep delivering correctly.
- UI copy (`ResellerList.tsx`/`ResellerDetailView.tsx`'s "Orders paused"/"Pause orders"
  button) needed no change — it already implied real enforcement, which is now true.

**Tests**: `src/modules/sales/quoting/tests/test_quoting.py` (service-level: paused
reseller refuses `issueQuote`, refuses `require_valid_quote` for an already-issued quote,
an unregistered/active reseller is unaffected) and
`tests/integration/test_resellers_graphql.py::test_issue_quote_and_submit_order_refuse_a_paused_reseller`
(full GraphQL + composition wiring: issues a quote, pauses the reseller, proves both
mutations now refuse, resumes, proves both work again).
