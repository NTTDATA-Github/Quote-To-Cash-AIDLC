---
id: BE-16
title: "DECIDED (products): no general sync layer being built — customer/price-list/UOM-tax sub-questions still open"
category: backend
severity: Medium
source: conversation follow-up (master data vs. O2C flow terms); decided (products only) 2026-12-24
status: Closed 2026-12-25 — all four sub-questions decided; no code needed for any of them
---

# No master-data-sync layer

## Decision (2026-12-24) — products only

The "build one reusable sync mechanism" direction is **rejected for products**: per
[BE-11](BE-11-product-catalog.md)'s decision, the wizard/subsidiary UI is being redesigned
to not need a product catalog at all ([FE-20](../frontend/FE-20-remove-product-matching-ui.md)),
so there's no sync job to build for that entity. **This does not resolve the other three
sub-questions below (customer master completeness, price lists, UOM/tax general exposure)
— they remain genuinely open.** Don't treat the products answer as having settled them;
revisit each on its own before building anything for it.

**Related**: [BE-11](BE-11-product-catalog.md) — product catalog, now decided (no catalog).
This ticket is what's left: the customer/price-list/UOM-tax questions BE-11's framing
originally bundled in, still unresolved.

## Problem

This system conflates two different kinds of data that need different treatment:

- **O2C transactional flow** — Quote, Order (SO), Shipment, Invoice. Created fresh per
  transaction, event-sourced, this system *is* the system of record for the transaction
  itself. This part is solid and already well-modeled.
- **Master/reference data** — products, customers, price lists, UOM, tax codes. The ERP is
  the system of record; this system should hold a synced, refreshable working copy, pulled
  ahead of time, not invented transaction-by-transaction.

There is currently no layer for the second kind at all, and each candidate for it has been
handled differently, by accident rather than decision:

- **Products**: deliberately removed (commit `8706ac6`), nothing put in its place — see
  BE-11.
- **Customers**: `BindingType` (`tenant_id`, `erp_instance_id`, `erp_customer_id`,
  `status` — `types.py:214-219`) is a bare routing pointer with no customer attributes at
  all (no name, address, credit terms). It exists only because `submitOrder` needs an
  `erp_customer_id` to send, not because anyone decided to sync a customer master.
- **Price lists**: no concept anywhere in `src/modules/sales/` or `src/modules/reference/`
  (confirmed: zero hits for `price_list`/`PriceList`). An operator types a price into
  `issueQuote` from memory or an external price sheet every time. Confirmed against real
  local Odoo: `product.pricelist` exists as a model there (0 rows in this demo data, but
  the model and API are real) — genuinely available from the ERP, just not read by
  anything here.
  - **UOM / tax codes — correction, not just capability flags**: NetSuite's config-engine
  profile (`config_engine/infrastructure/builtin_profiles/netsuite.json`) already does a
  *live* lookup for both, at submission time — `resolve_unit` queries SuiteQL's
  `unitstypeuom` table, `resolve_tax` queries `salestaxitem`, resolving a name to the
  ERP's internal id per order line, with no local cache. So for NetSuite, this ticket's
  "query live, no cache" pattern isn't hypothetical — it's already built, just scoped to
  order submission, not exposed as a general-purpose master-data read. Confirmed against
  real Odoo too: `uom.uom` (28 rows) and `account.tax` (2 rows) are real, queryable models
  there as well. The gap isn't "can we get this from the ERP" — we clearly can — it's
  "there's no reusable, general place to ask for it outside one order's submission path."
- `ReconcileSweeper` (`src/modules/integration/erp/application/reconcile.py`) — the one
  periodic background job that does exist — is purely transactional (order status,
  shipments, invoices). There is no equivalent sync job for reference data.

A real capability exists to build this on, but **only on the retired adapter class, not
in production** — checked directly: `ErpAdapter.list_items`/`list_customers` are
implemented on `NetSuiteAdapter` (`infrastructure/netsuite_adapter.py`) and proven working
via `scripts/mcp_erp.py`'s `list_items_op`, but `ConfigEngineAdapter` — what the registry
actually builds for NetSuite's real delivery today — has neither method. So this isn't a
dormant capability waiting to be wired up; it's a capability that exists on a class the
production registry no longer uses for NetSuite. Building this sync layer on the engine
means adding `list_items`/`list_customers` there fresh, not just removing the
`scripts/mcp_erp.py`-only restriction — coordinate with BE-15, which already needs to
decide the old classes' fate.

Separately, NetSuite's config-engine profile already proves "query the ERP live, cache
nothing" works in practice: it resolves unit-of-measure and tax-code names to NetSuite's
internal ids via live SuiteQL queries (`unitstypeuom`, `salestaxitem`) on every order
submission — see "UOM / tax codes" above. That's the pattern this ticket should probably
generalize, not a capability flag to add.

## Why it matters

Without a named, consistent answer for "what reference data do we hold a synced copy of,
and how is it refreshed," every master-data need gets solved in isolation and
inconsistently — a thin routing table here, a capability flag there, a removed module with
nothing in its place elsewhere, and an operator filling the gap from memory every time a
quote is priced. BE-11's catalog decision, customer-master completeness (flagged
separately in BE-10's binding/subsidiary-keying mismatch), and any future price-list or
tax/UOM need all deserve the same answer, decided once.

## Recommended fix — what's left after the products decision

- **Customer master**: decide whether `BindingType` grows real attributes (name, address,
  credit terms), or whether customer identity stays intentionally thin (a routing pointer
  only) because nothing in the product actually needs more than that yet. Given products
  just went the "redesign the UI, don't add data" way, check first whether anything
  *actually* needs a fuller customer master today, or whether this is the same answer
  again — don't build it speculatively.
- **Price lists**: still genuinely unscoped. Decide in or out, with reasoning — likely the
  same "no, operators type a price into the quote, that's the product" answer as products,
  but confirm rather than assume.
- **UOM/tax codes**: the narrow, per-submission live lookup NetSuite's engine profile
  already does (`resolve_unit`/`resolve_tax` via SuiteQL) stays as-is — it's scoped to one
  order's submission, not a general-purpose read, and nothing here suggests generalizing
  it is actually needed. Decide explicitly that this stays narrow, rather than leaving it
  an open question by omission.
- If any of these three turns up a real, current need (not a hypothetical one), build it
  as its own on-demand read against the connection's adapter — don't resurrect the "one
  general sync mechanism" idea just because three different entities exist; that framing
  is what led to over-scoping products in the first place.

## Acceptance criteria

- [x] Products: decided — no catalog, no sync mechanism (see BE-11/FE-20).
- [x] Customer master completeness (thin binding vs. real attributes) is an explicit
      decision, checked against an actual current need, not an accident of what
      `submitOrder` happened to need.
- [x] Price lists are explicitly scoped in or out, with the reasoning recorded.
- [x] UOM/tax codes' current narrow, submission-time-only scope is confirmed as
      intentional, not left an open question.

## Closed (2026-12-25)

**Checked before deciding, not assumed**: grepped the entire UI (`ui/src/data`,
`ui/src/features`) for any screen that reads a customer name/address/credit-terms concept
or a price-list concept — none exists. Every screen that shows "the customer" today does
so via the thin `BindingType` routing pointer or a reseller's own quote data, never a
synced customer master.

- **Customer master: stays thin, by decision.** Same reasoning as products (BE-11): no
  screen in this backlog's 65 tickets ever needed more than `erp_customer_id` + routing.
  If a real need for name/address/credit-terms surfaces later, build it as an on-demand
  read against the connection's adapter then — not a speculative sync layer now.
- **Price lists: out of scope, by decision.** Same answer as products: an operator types
  a price into `issueQuote` from their own knowledge/price sheet; that's the product,
  confirmed rather than assumed, same as products was.
- **UOM/tax codes: confirmed intentionally narrow.** NetSuite's config-engine profile's
  live `resolve_unit`/`resolve_tax` SuiteQL lookups (per-order-submission, no cache) stay
  exactly as scoped — nothing in this backlog needs a general-purpose master-data read for
  either, so generalizing it would be speculative, not demand-driven.

**Net**: no code required for this ticket. The "one general sync mechanism" framing that
originally bundled these four questions together is explicitly rejected for all four, not
just products — each was checked against an actual current need and found to have none.
