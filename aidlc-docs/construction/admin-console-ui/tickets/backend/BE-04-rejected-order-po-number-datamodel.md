---
id: BE-04
title: Expose whether an order's reference is a real PO number or an ERP-native fallback
category: Backend
severity: Low
source: UX Audit §20
status: Closed (commit f903b57)
---

# Expose whether an order's reference is a real PO number or an ERP-native fallback

**Page/component**: Orders list and detail header — `OrderDetailView.tsx:29-31`

## Problem
One sample order's `number` field (meant to hold the reseller's own PO reference) is hard-coded in the fixture to the same string as its internal database ID — not a runtime fallback, just how that one sample row happens to be authored.

**This turns out to already be answered, not open.** `client_reference` is a required,
non-null string on `submitOrder`/`OperatorOrder` (`schema.py:1354-1390`,
`types.py:78-92`) — an order placed through the normal reseller flow always has a real
reference. But an order **adopted directly from the ERP** (one entered in the ERP itself,
pulled in by `discoverOrders`/the reconciliation sweeper, never submitted through our
flow) genuinely can lack one, and all three adapters already have a settled (if
inconsistent) answer for it: NetSuite tries `externalId`, then its own `tranId`, then the
ERP order id (`netsuite_adapter.py:289,324`); Odoo tries its own order `name`
(`odoo_adapter.py:226`: `client_reference=str(order.get("client_order_ref") or name)`);
SAP never tries a reseller reference field at all and always uses the ERP order id
directly (`sap_adapter.py:138-141`). So the backend doesn't send null — it sends some
ERP-native value standing in for a PO reference, consistently, today, though the three
adapters don't agree on how hard they try first.

## Why it matters
The frontend shows that fallback value unlabeled, as if it were a real reseller PO number
— a raw ID with no indication anything unusual happened. The fix is a label, not a data
model decision; it just needs a flag to key off, which isn't on the schema yet.

## Recommended fix
Add a boolean (e.g. `OperatorOrder.clientReferenceIsErpNative`, or fold it into a reason
code) so the frontend can distinguish "this is the reseller's real PO number" from "this
is the ERP's own order id, used because no reseller reference exists," and label the
latter accordingly instead of presenting it as a PO number.

## Acceptance criteria
- [ ] The schema exposes whether an order's reference is a real reseller PO number or an
      ERP-native fallback.
- [ ] Frontend fallback label updated to match (tracked as a follow-up frontend ticket).

## Resolution (2026-12-24)

Added `client_reference_is_erp_native: bool` end to end, default `False`, set `True` only
on the ERP-adoption path (`OrderObserved`) — `submitOrder`/`OrderSubmitted` never sets it,
matching the ticket's finding that the normal reseller flow always has a real PO.

**Backend data model** (the schema gap this ticket names):
- `ErpPartnerOrder.client_reference_is_erp_native` (`erp/application/ports.py`) — the new
  field adapters fill in.
- All three read paths now set it, matching each adapter's own fallback order from the
  Problem section exactly:
  - NetSuite (`netsuite_adapter.py` `fetch_order`/`fetch_partner_orders`): `True` unless
    `externalId`/`externalid` is present.
  - Odoo (`odoo_adapter.py` `fetch_partner_orders`): `True` unless `client_order_ref` is
    present.
  - SAP (`sap_adapter.py` `fetch_partner_orders`): always `True` — SAP has no reseller
    reference field, per the Problem section.
  - The config-engine adapter that actually serves live NetSuite/Odoo traffic today
    (`registry.py`; the hand-written classes above are kept only for `scripts/mcp_erp.py`
    and the `test_*_differential.py` parity tests) computes the same thing from each
    builtin profile's own raw field, added as a second `extract` entry next to
    `client_reference` so it reads the field *before* the `||` fallback chain collapses it
    (`config_engine/infrastructure/builtin_profiles/{netsuite,odoo}.json`: `"!externalId"` /
    `"!client_order_ref"`; `sap.json` has no such field, so it's hard-coded to the JMESPath
    literal `` `true` ``).
- Threaded through `OrderService.observe_erp_order` → `Order.observe` →
  `OrderObserved` event → `OrderProjector` → `OrderProjectionStore`/
  `PostgresOrderProjectionStore` → `OperatorOrderView` (operator-only, like
  `erp_order_id` — `ResellerOrderView` is untouched, FR-19) → GraphQL `OperatorOrder.
  clientReferenceIsErpNative` (schema.py/types.py), exactly the field name the ticket
  suggested. New Postgres column via migration `0035_client_reference_is_erp_native.py`
  (`NOT NULL DEFAULT false`); `Order.snapshot_state`/`restore` and the `OrderObserved`
  event field both default `False` so existing event history and snapshots replay
  unchanged.

**Frontend** (done now rather than filed as a follow-up, since the two spots are trivial
once the flag exists): the admin console's actual `ui/src/features/orders/` tree (not the
`OrderDetailView.tsx:29-31` line numbers named in the ticket, which point at this same
file's header but drifted once the surrounding code grew) —
- `OrderList.tsx` (Orders list): appends "· no PO on file" to the reseller/subsidiary line
  when the order's reference is ERP-native.
- `OrderDetailView.tsx` (detail header): adds a "No PO on file — this is the ERP's own
  order reference" caption next to the status badge.
- Both read `OrderSummary.numberIsErpNative`/`OrderDetail.numberIsErpNative`
  (`data/orders/types.ts`), populated from the GraphQL `clientReferenceIsErpNative` field
  in `data/orders/api.ts`, and from the fixture data in demo/dev mode
  (`data/orders/fixtures.ts`) — including the one sample order the Problem section called
  out (`ord_b87128ea26ba`, whose `number` is hard-coded to its own id), now flagged
  `numberIsErpNative: true` instead of silently matching its id.

**Verification**: `pytest src tests -q` — 791 passed, 4 skipped (same as the pre-change
baseline). `npm run check` in `ui/` — typecheck, lint, stylelint, prettier all clean;
97/97 vitest passing (same baseline). The two differential tests that compare the
hand-written adapters against the config-engine adapter
(`test_odoo_differential.py`/`test_sap_differential.py::test_fetch_partner_orders_results_match`)
caught a real inconsistency mid-change (the engine's fallback-chain-collapsed
`client_reference` can't be negated to detect the fallback) and are green again now that
the engine profiles extract the flag from the raw field instead.

**Left out**: the reconciliation/discovery logic itself (`composition.py`'s
`discover_orders`) only gained the one line needed to pass the adapter's flag through to
`observe_erp_order` — no behavior change, per the ticket's scope. `GroupDetail.tsx`
(Conflicts page), which also shows an order's reference, was left unlabeled — the ticket
names only the Orders list and detail header.
