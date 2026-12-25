---
id: FE-20
title: Remove the wizard's product-matching step and SubsidiaryDetail's products summary
category: frontend
severity: Medium
source: BE-11/BE-16 decision (2026-12-24) — no product catalog, stored or live-queried
status: Closed (commit 074cb67)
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

## Resolution (2026-12-24)

Removed both surfaces entirely, per BE-11/BE-16's "no product catalog, ever" decision.

**Wizard**: deleted `StepProducts.tsx`. The wizard is now 6 steps (was 7); step 7 "Test
and go live" is renumbered to step 6. `WIZARD_STEPS` (`search.ts`), `STEP_INFO`
(`steps.ts`), `shownStep`'s clamp, and `WizardFooter`'s `step` prop in
`StepTestGoLive.tsx` all updated to match. Removed `matchedText` (`steps.ts`),
`productsSchema`/`toProductsPatch`/`ProductsValues` and the unused `goLiveSchema`
(`schemas.ts`), and the `.codeInput`/`.unmatched`/`.upload`/`.upload:focus-within` rules
from `Wizard.module.css`.

**Data layer**: removed `DraftProduct`/`ProductMatchResult` and the `products` field from
`ConnectionDraft`/`DraftPatch` (`connections/types.ts`); removed `uploadProductMatches`/
`copyProductMatches`, `matchRows`/`readText`/`CODE`, and the products branch of
`applyPatch` from `connections/api.ts` (that whole file was then rewritten for BE-05/BE-25
— see those tickets); removed `portalProductFixtures`/`productMatchFixtures` and
`copySource` (only ever used by the product-copy feature) from `connections/fixtures.ts`.

**Subsidiary detail**: removed the `Products` component and its call site from
`SubsidiaryDetailView.tsx` (including its already-real-backend placeholder branch —
"Product code matching isn't wired to the real backend yet" — which is now moot).
Removed `productOwner`/`products` from `ConnectionOption`/`SubsidiaryDetail`
(`subsidiaries/types.ts`), `matchProduct` from `SubsidiariesApi` and both its fixture and
real-backend implementations (`subsidiaries/api.ts`), and the matching fields from
`ConnectionRecord`/fixture data (`subsidiaries/fixtures.ts`). Deleted the one test that
exercised the removed panel (`SubsidiariesPage.test.tsx`, "matches an unmatched product
code") rather than skip it.

Also fixed, found in the course of this: the wizard's draft-ID URL-search validation
regex (`DRAFT_ID` in `search.ts`) only allowed hyphens, not underscores — harmless while
every draft ID was fixture-generated with a hyphen (`newId`), but would have silently
dropped a real, backend-generated `draft_<hex>` ID (BE-05) from the URL. Fixed to allow
both.

Verified: `npm run check` is clean (typecheck, eslint --max-warnings 0, stylelint,
prettier, vitest) with the step removed and no orphaned reference anywhere in the
repository (checked by `grep`, not assumed).
