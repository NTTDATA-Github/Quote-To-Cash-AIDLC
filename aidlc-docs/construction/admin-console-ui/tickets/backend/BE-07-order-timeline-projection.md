---
id: BE-07
title: Orders query has no filtering/pagination, and no narrative timeline projection
category: backend
severity: High
source: schema-gap-analysis (ui/src/data/orders/types.ts vs src/api/graphql/operator/schema.py)
status: Closed (commit 8bf9a63)
---

## Closed

All six acceptance criteria pass, verified by the full test/lint bar and a live
in-browser check against the real backend. The open question (whether `payload` already
captured what the timeline needs) resolved to "no" — this was genuinely new write-time
capture (`OrderSentToErp`/`OrderConfirmed`/`OrderClosed`/`OrderCancelled` gained
default-valued fields, zero migration), not just a read-side projection, exactly as the
ticket flagged it might be.

A real bug was caught during live verification: the capture was first added to the
hand-written `OdooAdapter`/`NetSuiteAdapter`, which turn out to be dead code in
production (kept only for `scripts/mcp_erp.py` and differential tests) — the real path
is `ConfigEngineAdapter`. Moved there once live testing showed null values on fresh
orders.

Known minor leftover, accepted rather than cleaned up: the now-pointless capture code in
the dead `OdooAdapter`/`NetSuiteAdapter` classes was left in place (harmless — their
differential tests don't check the new fields). Not worth its own ticket.

## Area

Orders (`ui/src/data/orders/types.ts`) vs. the existing operator GraphQL schema
(`Query.orders`, `OperatorOrder`, `OrderEventType` — `src/api/graphql/operator/schema.py:465`,
`types.py:78-92,286-296`).

## Problem

Two separate gaps found comparing the revamped Orders page to the existing schema:

**1. No filtering or pagination on the orders query.** `OrderFilter`/`OrderPage`
(`orders/types.ts:28-43`) expect server-side filtering by date range, "has a problem",
free-text search, status and subsidiary, plus page/pageSize. The existing `orders` query
(`Query.orders`) takes no arguments at all and returns the full flat list — every one of
those filters and the pagination itself would have to happen client-side against a list
that, on a tenant with real order volume, is not a list a browser should pull whole.
`OrderSummary.hasProblem`'s own comment (`orders/types.ts:25`) defines "problem" more
broadly than "has an open conflict": "rejected, held or waiting, or an update that could
not be delivered" — so the filter needs to fold in order status and failed-delivery state
too, not just a join against open conflicts.

**2. No presentation-ready timeline.** The UI's `OrderEvent` (`orders/types.ts:66-82`) is a
narrative, discriminated-union timeline built for display: "received" (from/channel/lines),
"sent" (erpName/erpOrderNumber/the exact outbound request with secrets redacted), "refused"
(erpName/reason), "update_sent" (status + a list of per-endpoint `Delivery` attempts with
retry timing), etc. The backend's `OrderEventType` (`types.py:286-296`) is deliberately the
opposite: the raw event-sourcing stream exactly as stored — `event_type`, `version`,
`occurred_at`, `payload: JSON` — meant for the developer/event view, not a screen. Turning
one into the other today would mean the frontend parsing raw event `payload` JSON and
re-deriving the narrative itself, duplicating logic (delivery attempt/retry accounting
in particular) that already exists server-side for `NotificationType`.

**3. Smaller field gaps on the same two types.** `OrderLine` wants `resellerCode` and
`erpItem` as two distinct fields (`orders/types.ts:84-92`) — `OperatorOrderLineType` has
only one `product_key` (`types.py:49-60`), with no second, ERP-native item code alongside
it. `ResendResult` (`orders/types.ts:104-107`, "resend this order's update to the
reseller") has no matching mutation — the closest existing action,
`pauseWebhookEndpoint`/`resumeWebhookEndpoint`, operates on an endpoint, not a specific
missed delivery for one order. And `OrderSummary.status` collapses what the backend tracks
as four separate enums (`status`, `fulfillment_status`, `delivery_status`,
`invoice_status`) into one of five UI values (`confirmed | waiting | rejected | closed |
held`) — that collapsing rule needs to be defined and done server-side, not guessed
per-screen on the frontend. **One specific case worth naming explicitly within "waiting"**:
confirmed by reading both adapters, a pushed order lands in the ERP unconfirmed by design
— Odoo's `submit()` creates a `sale.order` in `state: "draft"` (a Quotation) and never
calls `action_confirm`; NetSuite's own status mapper comment calls "Pending Approval"
"deliberately no-transition: the order exists but isn't confirmed yet." Both map to no
canonical transition at all (`_map_odoo`/`_map_netsuite` return `None`), so an order can
sit as "waiting" indefinitely with zero distinction between "ERP hasn't gotten to it yet"
and any other reason — and nothing reminds anyone it needs a human in the ERP to confirm
it. Worth a distinct sub-status or a cause in BE-06's conflict grouping (e.g. "N orders
pending ERP confirmation, oldest 9 days") rather than leaving it indistinguishable from
every other "waiting" order.

## Why it matters

This is the single biggest blocker to wiring the Orders list and the order detail page to
anything real. Pagination/filtering is needed just to make the list page usable at real
data volume; the timeline projection is needed for the whole order-detail screen, which is
the audit's primary "what happened to this order" view operators rely on for conflict
triage.

## Recommended fix

- Add filter arguments to `orders` (`range`, `hasProblem`, `q`, `status`, `subsidiaryId`)
  and change its return to a page shape (`items`, `total`, `page`, `pageSize`), matching
  `OrderPage`. The filtering logic — date range, free-text match, and "has a problem" per
  its own broader definition above — is new query/repository work, not just a schema
  change.
- Add a resolver that projects one order's event stream into the UI's `OrderEvent` shape —
  a mapping from `OrderEventType.event_type` + `payload` onto one of the union's variants,
  plus joining in `NotificationType` rows for the `update_sent`/delivery-attempt variant.
  **Open question, check before scoping this as "just a projection":** confirm the event
  store's `payload` actually captures what the narrative variants need — the redacted
  outbound request (`"sent"`), which setup/credentials were used, and the raw native
  status value read back (`"status_read"`). If any of that was never recorded to begin
  with, this is new data capture at write time, not only a read-side projection; and
  `NotificationType` has no `next_attempt_at`-equivalent field today either, which the
  UI's `Delivery.nextAttemptAt` needs.
- `connection: Named` on `OrderDetail` needs `owning_erp_instance_id` resolved to its
  `ErpInstance` label — a field resolver, not new domain logic.
- Add the ERP-native item code alongside `product_key` on order lines, a mutation to
  re-send one order's missed update to the reseller (likely wrapping the same delivery
  path `pauseWebhookEndpoint`'s dispatcher already has), and define the four-enum-to-one
  collapsing rule as a resolver on `OperatorOrder` rather than UI logic.

## Acceptance criteria

- [ ] `orders` accepts the five `OrderFilter` fields and returns a paginated result.
- [ ] A query (or a field on `OperatorOrder`) returns the order's event history already
      shaped as the UI's `OrderEvent` union, including delivery attempts with retry timing.
- [ ] Order detail's `connection` field resolves to the ERP instance's display name, not
      just its id.
- [ ] Order lines expose both the portal product key and the ERP's own item code.
- [ ] A mutation resends one order's update to the reseller and reports the outcome.
- [ ] The single UI `status` value is computed server-side from the four underlying
      status enums, with the mapping documented.

## Related

- [FE-07](../frontend/FE-07-mobile-list-detail-layout.md) — same page, different (layout) problem.
