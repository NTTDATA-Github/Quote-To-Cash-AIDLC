---
id: BE-09
title: SubsidiaryType is missing most of what the Subsidiary page needs, including a pending-move approval state
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/subsidiaries/types.ts vs src/api/graphql/operator/schema.py)
---

## Area

Subsidiaries (`ui/src/data/subsidiaries/types.ts`) vs. `Mutation.set_erp_route`
(`src/api/graphql/operator/schema.py:1280-1296`) and `SubsidiaryType`
(`types.py:230-235`).

## Problem

`SubsidiaryType` today is four fields: `subsidiary_id`, `name`, `country`, `language`
(`types.py:230-235`). `SubsidiarySummary`/`SubsidiaryDetail`
(`subsidiaries/types.ts:65-110`) need considerably more: a `status`
(`"receiving" | "paused"` — nothing pauses a subsidiary on the backend today, only
`pauseErpInstance` pauses the connection it routes through), `problems`
(held-order count / "connection can't take orders" derived facts), `timeZone`, `currency`,
a `location`, which ERP companies the connection's `erp_instance` exposes to pick from
(`ConnectionOption.companies`/`ErpCompany` — `subsidiaries/types.ts:16-47`, nothing like
this is returned by `erpInstances` today), and reseller usage (`resellers: {total, top}`
— needs a query joining bindings/orders by subsidiary, nothing to port from, straight new
work). One more structural mismatch in the same area: SAP's "ERP company" is a composite
(`SapSalesArea`: `salesOrg`/`channel`/`division`), but `setErpRoute` takes one
`erp_company_id` string (`schema.py:1281-1296`) — that single string would need to encode
all three, or the mutation needs to grow SAP-specific fields.

On top of those missing fields, `SubsidiaryDetail.pendingMove`
(`subsidiaries/types.ts:83-89,106`) models a requested "change where this subsidiary's
orders go" as a `PendingMove` with a future `switchOverOn` date and a note — explicitly
"changes nothing until it is approved." This is one of (at least) two surfaces the UX audit
found with "waiting for approval" language and no real approve action, alongside the ERP
type draft (see BE-01); the backend's equivalent, `setErpRoute`, has no pending state at
all — it updates the subsidiary's route synchronously in the same call
(`schema.py:1292`).

## Why it matters

Re-routing a subsidiary's orders to a different ERP connection is exactly the kind of
change that benefits from a scheduled, reviewable cutover rather than an instant switch —
in-flight orders and open conflicts on the old connection need to resolve before the
switch, which a same-call mutation can't account for.

## Recommended fix

- Extend `SubsidiaryType` with the missing display fields (`status`, `problems`,
  `timeZone`, `currency`, `location`) — mostly straightforward additions, some (`problems`,
  `status`) derived from existing order/conflict/erp_instance state rather than new columns.
- Add a companies-for-connection query so the subsidiary form's "where its orders go"
  picker has something real to read from an ERP instance, instead of a fixture list.
- Build the pending-move approval on BE-01's workflow rather than inventing a second one: a
  requested subsidiary move is a pending change of the same shape BE-01 already needs (who
  requested it, who can approve it, what it does once approved).
- Add a `requestSubsidiaryMove(subsidiaryId, toConnectionId, switchOverOn, note)` mutation
  that records the request without changing the live route, and have the approval
  workflow's "approve" action invoke the existing `setErpRoute` logic on `switchOverOn`
  (or immediately, if that's the simpler first cut — the UI doesn't require a true
  scheduled job on day one, only that nothing moves before approval).
- Expose the pending request on `SubsidiaryType` so the UI can render the "requested move,
  not yet approved" banner it already has a type for.

## Acceptance criteria

- [ ] `SubsidiaryType` exposes status, problems, timeZone, currency, and location.
- [ ] A query returns the ERP companies a connection exposes, for the "where its orders
      go" picker — including a composite SAP sales-area shape, not just one string id.
- [ ] A query returns a subsidiary's reseller usage (total and top resellers by recent
      order count).
- [ ] Requesting a subsidiary move does not change its live ERP route.
- [ ] The pending request is visible on the subsidiary.
- [ ] Approving the request (via BE-01's workflow) applies the route change.
- [ ] Rejecting it discards the request with no change to the live route.

## Related

- [BE-01](BE-01-approval-workflow-auth.md) — the shared approval workflow this builds on.
