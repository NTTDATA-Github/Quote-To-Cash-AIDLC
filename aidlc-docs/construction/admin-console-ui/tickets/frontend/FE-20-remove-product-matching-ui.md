---
id: FE-20
title: Remove the wizard's product-matching step and SubsidiaryDetail's products summary
category: frontend
severity: Medium
source: BE-11/BE-16 decision (2026-12-24) — no product catalog, stored or live-queried
---

# Remove the wizard's product-matching step and SubsidiaryDetail's products summary

**Decision this implements**: [BE-11](../backend/BE-11-product-catalog.md) — no product
catalog, in this app or queried live from the ERP. Product identity and price live on the
quote line, per order, exactly as Increment 7 already set up
(`quoting/domain/models.py`'s `QuoteLine.name`/`unit_price`). These two UI surfaces are
the only places left assuming a catalog exists; neither has any real data behind it today
(both are 100% fixture), and under the decision neither ever will.

## What to remove/redesign

1. **Connect wizard's product step** — `ui/src/features/setup/connections/wizard/
   StepProducts.tsx`, backed by `DraftProduct`/`ProductMatchResult` in
   `ui/src/data/connections/types.ts:166-222`. This step asks the operator to match
   portal products to ERP item codes, one at a time or via file upload, before finishing
   a connection. Remove the step from the wizard entirely (renumber subsequent steps), or
   replace it with nothing if the wizard flow handles a removed step cleanly already —
   check `ui/src/features/setup/connections/wizard/` for how steps are sequenced before
   assuming either is free.
2. **`SubsidiaryDetail.products`'s "N matched, M unmatched" summary** —
   `SubsidiaryDetailView.tsx`'s `Products` component (~line 243), which also has a
   product-matching mini-form backed by `subsidiariesApi.matchProduct`. Remove the
   component and its backing type/API call; check `AddSubsidiaryForm.tsx` and
   `ChangeConnectionDialog.tsx` for any import of `SubsidiaryDetail.products` or related
   types that would need adjusting once the field is gone from the type.

## Why it matters

Both surfaces currently show fixture numbers with no connection to anything real — a user
acting on "3 unmatched products" is acting on data that was never computed. Removing them
is a net simplification (less UI, less fixture data to maintain, one fewer step in an
already-long wizard), not a loss of a real feature.

## Recommended fix

- Remove `StepProducts.tsx` from the wizard's step sequence; delete `DraftProduct`,
  `ProductMatchResult`, and related fixture data once nothing references them.
- Remove the `Products` component from `SubsidiaryDetailView.tsx`; remove `products` from
  `SubsidiaryDetail`'s type and its fixture; remove `subsidiariesApi.matchProduct`.
- Check `ui/src/data/connections/types.ts` and `ui/src/data/subsidiaries/types.ts` for
  anything else that only existed to support these two surfaces (e.g. a step-count
  constant, a wizard progress label) and clean those up too — don't leave an orphaned
  "Products" label pointing at a step that no longer exists.
- Re-run the wizard end to end (or its existing tests) to confirm step numbering/progress
  indicators still make sense with one fewer step.

## Acceptance criteria

- [ ] The connect wizard no longer has a product-matching step; remaining steps are
      correctly renumbered/relabeled.
- [ ] Subsidiary detail no longer shows a products matched/unmatched summary or a
      product-matching form.
- [ ] No orphaned type, fixture, or API function remains for either removed surface
      (checked by search, not assumed).
- [ ] Existing wizard/subsidiary tests pass with the step removed, updated to match the
      new step count rather than skipped.
