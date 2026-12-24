---
id: BE-09
title: SubsidiaryType is missing most of what the Subsidiary page needs, including a pending-move approval state
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/subsidiaries/types.ts vs src/api/graphql/operator/schema.py)
status: Closed (commit 08b2f82)
---

## Closed

All six acceptance criteria pass: the missing display fields, the companies-for-connection
and reseller-usage queries, the pending request exposed on `SubsidiaryType`, and the
fixture-only UI layer replaced with real GraphQL (the `VITE_DATA_SOURCE` switch FE-19
used). This is what makes BE-01's `ApprovalActions` component — mounted but inert on this
page until now — actually functional. Live-verified end to end: a real unrouted
subsidiary, a real requested move, a different real ADMIN approving/rejecting it, each
re-confirmed via direct GraphQL. One real regression this ticket introduced
(`SubsidiarySummary.connectionId`/`connectionName` becoming nullable broke
`resellers/api.ts`'s assumption that they're never null) was caught on review — via
`git stash` + a clean `tsc` run, not just checking the erroring file's own diff — and
fixed with an honest rejection rather than papering over the type error.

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

## Update (2026-12-24): BE-01 already built the approval half

BE-01 (closed) built the generic `ApprovalRequest` primitive and a `subsidiary_move` kind
on it already: `requestSubsidiaryMove(subsidiaryId, erpInstanceId, erpCompanyId,
switchOverOn, note)` opens a pending request without touching the live route; approving
(via BE-01's `approveRequest`/`rejectRequest`, ADMIN-only, self-approval refused
server-side) calls the existing `setErpRoute` logic; `setErpRoute` itself now refuses a
second, different direct route once one exists. BE-01 also built the shared
`ApprovalActions` UI component and mounted it on the Subsidiary detail page — but it
renders nothing today because the page has no real subsidiary ids (`ui/src/data/
subsidiaries/` is 100% fixture-backed; fixture ids like `"sub-netsuite-distribution"`
never match real `oc_<hex>` ids).

**So this ticket's approval-workflow acceptance criteria (requesting doesn't change the
live route; pending request visible; approve applies; reject discards) are already built
on the backend — don't rebuild them.** What's left is wiring real subsidiary data through
so that machinery (and BE-01's already-mounted UI) actually works: the missing display
fields below, a real GraphQL-backed Subsidiaries page (replacing the fixture layer,
similar to what FE-19 did for Orders), and exposing the pending request on the real
`SubsidiaryType` so the UI's "requested move, not yet approved" banner has real data.

## Recommended fix

- Extend `SubsidiaryType` with the missing display fields (`status`, `problems`,
  `timeZone`, `currency`, `location`) — mostly straightforward additions, some (`problems`,
  `status`) derived from existing order/conflict/erp_instance state rather than new columns.
- Add a companies-for-connection query so the subsidiary form's "where its orders go"
  picker has something real to read from an ERP instance, instead of a fixture list.
- The approval mechanism itself (decided above) is already built — use
  `requestSubsidiaryMove`/`approveRequest`/`rejectRequest` as-is, don't rebuild them.
- Expose the pending request on `SubsidiaryType` so the UI can render the "requested move,
  not yet approved" banner it already has a type for, and so BE-01's already-mounted
  `ApprovalActions` component has something real to show.
- Replace the fixture-only Subsidiaries data layer (`ui/src/data/subsidiaries/`) with real
  GraphQL calls, same pattern FE-19 used for Orders — this is what makes everything above
  (and BE-01's inert UI) actually functional rather than just schema-complete.

## Acceptance criteria

- [ ] `SubsidiaryType` exposes status, problems, timeZone, currency, and location.
- [ ] A query returns the ERP companies a connection exposes, for the "where its orders
      go" picker — including a composite SAP sales-area shape, not just one string id.
- [ ] A query returns a subsidiary's reseller usage (total and top resellers by recent
      order count).
- [x] Requesting/approving/rejecting a subsidiary move: already built by BE-01 — reuse,
      don't rebuild.
- [ ] The pending request is visible on the real `SubsidiaryType` (not just existing on
      the backend primitive).
- [ ] The Subsidiaries page is wired to real GraphQL data (no more fixtures), so BE-01's
      already-mounted `ApprovalActions` component is functional on this page too.

## Related

- [BE-01](BE-01-approval-workflow-auth.md) — the shared approval workflow this builds on.
