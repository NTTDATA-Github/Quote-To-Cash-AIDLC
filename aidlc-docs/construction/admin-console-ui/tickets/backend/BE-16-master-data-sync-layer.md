---
id: BE-16
title: No master-data-sync layer — products, customers, price lists, UOM/tax are each handled differently, or not at all
category: backend
severity: High
source: conversation follow-up (master data vs. O2C flow terms)
---

# No master-data-sync layer

**Related**: [BE-11](BE-11-product-catalog.md) — product catalog is the first, already-
identified instance of this gap; its three options (stored catalog / live query / redesign
the UI) should be decided as *this* pattern, not catalog-by-catalog. This ticket supersedes
BE-11's framing without replacing BE-11 itself — close them together.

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

## Recommended fix

- Name the distinction explicitly (an ADR is the right vehicle): master/reference data is
  synced from the ERP and cached, never authored directly in this system; O2C documents
  (Quote/Order/Shipment/Invoice) are authored here and are this system's own record.
- Design one sync mechanism, reused for every master-data entity, not one each:
  a job (on-demand first; scheduled later, same shape as `ReconcileSweeper`'s role for
  transactional data) that calls each ERP connection's adapter read capability
  (`list_items`/`list_customers`, extended to cover price lists/UOM/tax codes as adapters
  gain the capability) and refreshes a locally cached copy per connection.
- Decide per entity, using that one mechanism, instead of BE-11's isolated three-way
  choice: for products specifically, weigh "cache via this sync job" against "query live,
  no cache" against "redesign the UI around no catalog" — the same three options BE-11
  named, but now as instances of one pattern, not a one-off call.
- Extend `list_items`/`list_customers` (or an equivalent) to Odoo and SAP's adapters if
  any master-data entity needs to be synced from them — today only NetSuite implements it.
- Customer master: decide whether `BindingType` grows real attributes (name, address,
  credit terms) via this same sync mechanism, or whether customer identity stays
  intentionally thin (a routing pointer only) because nothing in the product actually
  needs more than that yet — don't leave it undecided by omission, the way it is today.

## Acceptance criteria

- [ ] A documented distinction between master/reference data and O2C transactional data
      exists (recommend an ADR).
- [ ] One sync mechanism exists and is used for at least one master-data entity end to end
      (recommend products, closing BE-11 through it) — not a bespoke one-off.
- [ ] The sync mechanism reuses the adapter's existing read capability
      (`list_items`/`list_customers`) rather than inventing a second way to read from an
      ERP.
- [ ] Customer master completeness (thin binding vs. real attributes) is an explicit
      decision, not an accident of what `submitOrder` happened to need.
- [ ] Price lists and UOM/tax codes are each explicitly scoped in or out of this sync
      layer for now, with the reasoning recorded — not silently left unmodeled.
