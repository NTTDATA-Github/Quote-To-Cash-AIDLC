---
id: BE-11
title: No product catalog or per-connection ERP product-code mapping on the backend
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/connections/types.ts, subsidiaries/types.ts vs backend)
---

## Area

Connect wizard product step (`DraftProduct`, `ProductMatchResult` in
`ui/src/data/connections/types.ts:166-222`) and `SubsidiaryDetail.products`
(`ui/src/data/subsidiaries/types.ts:109`) vs. the backend, which has no product/catalog
module (confirmed: no `Product`/`ProductCatalog` type anywhere under `src/modules/` or
`src/shared/`).

## Problem

The wizard's product step expects a catalog of portal products (`DraftProduct`: a
`productId`, display `name`, portal `code`, `unit`) that the operator matches against ERP
item codes per connection (`erpCode`), either one at a time or by uploading a file
(`ProductMatchResult.matched`/`.skippedRows`). `SubsidiaryDetail.products` separately
reports how many of a connection's shared products are matched vs. unmatched
(`{matched: number, unmatched: string[]}`).

There is no backend concept of a portal product today — but this isn't an oversight, it's
a reversal of a deliberate earlier decision. Commit `8706ac6`
("Increment 7: subsidiary-to-ERP routing, drop shared catalog...") removed a shared
catalog on purpose, and the code that replaced it says why: `ordering/domain/models.py:20`
notes product-key validation happens "at placement... no shared catalog to look it up
from," and `quoting/domain/models.py:50` has each quote line carry its own `name`/
`unit_price` rather than resolving them from a catalog. Each ERP adapter does its own,
separate sanity check that an order's `product_key` is a real SKU *in that ERP* — not in a
portal catalog (`netsuite_adapter.py:445-446`: "catalog drift worth a human looking at").
So today, pricing and product identity come from the quote itself, per subsidiary, with no
shared catalog in between.

## Why it matters

Reintroducing a shared catalog isn't just new backend surface, it's walking back Increment
7's design — worth a conscious decision, not an assumed restore. Today, regardless of that
decision, the wizard's product-matching step and the subsidiary detail page's "products: N
matched, M unmatched" summary have no real data to show; they're pure fixture with nothing
to wire to. Reintroducing the catalog is what would give them something real — the
decision above is about whether that's the right fix, versus redesigning those two UI
pieces around the no-catalog model instead.

## Recommended fix

- First, confirm with whoever made the Increment 7 call whether reintroducing a catalog is
  actually wanted, or whether the wizard/subsidiary UI should instead be redesigned around
  the per-quote-line model that replaced it (no catalog, no matching step at all). This
  ticket assumes the former only because the UI was built that way; it may be the UI that
  needs to change instead.
- **A third option worth weighing before committing to a stored catalog**: `list_items`/
  `list_customers` exist and work, but **only on the old `NetSuiteAdapter` class**
  (`src/modules/integration/erp/infrastructure/netsuite_adapter.py`) — checked directly:
  `ConfigEngineAdapter`, which the registry now actually builds for NetSuite's real
  delivery, has no `list_items`/`list_customers` at all. So "reuse the existing
  capability" isn't free: either add an equivalent read operation to the config engine
  (new work, not reuse), or call the old, no-longer-used-for-delivery `NetSuiteAdapter`
  class just for this one read — which re-creates the exact "two adapter implementations
  for one ERP" problem BE-15 is trying to retire. Decide this alongside BE-15, not
  separately from it. The underlying idea — query the ERP's real item list on demand
  instead of storing a copy — is still sound and worth comparing against a stored catalog;
  it just needs a real home in the engine, not an assumed drop-in.
- If reintroducing a stored catalog instead: add a product catalog as a new, small
  reference-data module (same shape as `src/modules/reference/` already is for
  connections/tenancy): `product_id`, `name`, `code`, `unit`.
- Add a per-connection mapping table from `product_id` to that ERP connection's item code
  (what `DraftProduct.erpCode` and `ConnectionSubsidiary`'s shared product codes already
  assume exists).
- The file-upload match path (`ProductMatchResult`) needs a defined input format and
  row-level validation, matching rows by portal `code` and reporting `skippedRows` for
  anything that didn't match — same shape as the sample-file handling the mapping jobs
  already do (`SampleFileInput`), reusable pattern.

## Acceptance criteria

- [ ] Portal products can be listed and queried by connection.
- [ ] A connection's product-to-ERP-code mapping can be read and updated, one at a time
      and via a bulk file upload.
- [ ] `SubsidiaryDetail.products` (`matched`/`unmatched`) is computed from real mapping
      data, not a fixture count.

## Related

- [FE-04](../frontend/FE-04-wizard-odoo-option.md) — same wizard, different (ERP picker) gap.
