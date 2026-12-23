---
id: BE-04
title: Expose whether an order's reference is a real PO number or an ERP-native fallback
category: Backend
severity: Low
source: UX Audit §20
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
