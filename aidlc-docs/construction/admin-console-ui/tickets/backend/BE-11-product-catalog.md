---
id: BE-11
title: "DECIDED: no product catalog — redesign the wizard/subsidiary UI instead (see FE-20)"
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/connections/types.ts, subsidiaries/types.ts vs backend); decided 2026-12-24
status: Closed — no backend work needed; the actual work (FE-20) is closed
---

## Decision (2026-12-24)

**No catalog, stored or live-queried.** The wizard's product-matching step and
`SubsidiaryDetail.products`' matched/unmatched summary are being redesigned away, not
backed by a new module. **No backend work is needed for this ticket** — the actual work is
[FE-20](../frontend/FE-20-remove-product-matching-ui.md), which removes/redesigns the two
UI surfaces that currently assume a catalog exists. Keep this file as the record of why.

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
shared catalog in between — **and the decision above keeps it that way.**

## Why it matters

Reintroducing a shared catalog would have been walking back Increment 7's design — worth a
conscious decision, not an assumed restore. That decision has now been made: don't walk it
back. The wizard's product-matching step and the subsidiary detail page's "products: N
matched, M unmatched" summary have no real data behind them and never will under this
decision; FE-20 removes them rather than giving them something to show.

## Why not the other two options (for the record)

- **Live-query the ERP** (`list_items`/`list_customers`) was real and working — but only on
  the retired `NetSuiteAdapter` class, not on `ConfigEngineAdapter` (what the registry
  actually builds for NetSuite delivery today). Making this work would mean adding the
  capability to the engine fresh, for a UI step the quote-per-line model doesn't actually
  need. Not worth building for a step that's being removed.
- **A stored, synced catalog** (BE-16's broader framing) has the same problem one level up:
  real backend work, for UI that shouldn't exist under the quote-per-line pricing model.

## Acceptance criteria

- [x] Decided: no catalog, no backend module, no live-query integration for this purpose.
- [ ] See [FE-20](../frontend/FE-20-remove-product-matching-ui.md) for the UI-side
      acceptance criteria — this ticket's own backend criteria no longer apply.

## Related

- [FE-20](../frontend/FE-20-remove-product-matching-ui.md) — the actual work this decision
  produces.
- [BE-16](BE-16-master-data-sync-layer.md) — same decision, for the broader master-data
  question (customers, price lists, UOM/tax).
- [FE-04](../frontend/FE-04-wizard-odoo-option.md) — same wizard, different (ERP picker) gap.
