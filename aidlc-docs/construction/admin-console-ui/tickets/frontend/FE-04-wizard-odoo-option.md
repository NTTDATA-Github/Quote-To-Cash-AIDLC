---
id: FE-04
title: Connect-an-ERP wizard's ERP picker omits Odoo
category: Frontend
severity: High
source: UX Audit §6
status: Closed (commit 074cb67)
---

# Connect-an-ERP wizard's ERP picker omits Odoo

**Page/component**: Setup → ERP connections → Connect an ERP, Step 1 — `ui/src/features/setup/connections/wizard/StepChooseErp.tsx`, data from `ui/src/data/connections/fixtures.ts:319`

## Problem
Setup → ERP types lists three live types (SAP S/4HANA, NetSuite, Odoo), but the wizard's Step 1 offers only SAP S/4HANA and NetSuite as "Ready to connect." `wizardErpTypeFixtures` is a separate, hand-maintained list, independent of the real ERP-types list it should mirror. Adding a second connection to an ERP that already has one isn't itself broken — SAP, which already has two connections, worked fine through all 7 steps — the gap is specifically that Odoo never appears as an option.

## Why it matters
A user with a live Odoo connection who wants to connect a second Odoo company has no way to do it from the wizard's own list, and is routed instead to "Not in the list?," which looks like it's for a brand-new ERP type, not one the product already fully supports.

## Recommended fix
Drive Step 1's options from the same data Setup → ERP types already uses, instead of the separate hand-maintained fixture list.

## Acceptance criteria
- [ ] Step 1 lists every live ERP type from Setup → ERP types, including Odoo
- [ ] Adding a new type to Setup → ERP types in future requires no separate update to the wizard's fixture list

## Resolution (2026-12-24)

`wizardErpTypeFixtures` (`ui/src/data/connections/fixtures.ts`) is now derived from
`erpTypes`/`erpTypeDetails` (`ui/src/data/fixtures/erpTypes.ts`) — the same data Setup →
ERP types itself reads (`data/api.ts`'s `erpTypes()`/`erpTypeDetail()`, both fixture-backed
today, with no real-backend equivalent to migrate to; see BE-25's resolution for why a
different, unused real `ERP_TYPES_QUERY` is not this page's data source). Every type with
`live !== null` gets a wizard entry — Odoo included — built from its real `id`/`name`
and `erpTypeDetails[id].shortName`; `dynamics-365` (`live: null`) is correctly excluded.

The two things this list has that Setup → ERP types doesn't — `standardFieldCount` and
`mappingPreview` — stay as a small, wizard-only "extras" lookup keyed by type ID
(`WIZARD_STANDARD_FIELD_COUNT`/`WIZARD_MAPPING_PREVIEW`), combined with the canonical list
at runtime rather than duplicating it. Odoo's extras reuse real data already in the
codebase rather than invented numbers: `standardFieldCount: 22` matches
`mappingFixtures.odoo.totalFields.send` (`data/mapping/fixtures.ts`), and its two
`mappingPreview` rows (`partner_id`, `client_order_ref`) are drawn from that same file's
real Odoo field list. Odoo's `copySource` points at the existing `northstar-odoo`
connection fixture, same pattern as SAP/NetSuite's.

Added `ui/src/data/connections/fixtures.test.ts` to lock this in: Step 1's list always
equals Setup → ERP types' live set (Odoo included, Dynamics 365 excluded), and Odoo's
extras are non-empty rather than a silent blank. `npm run check` is clean.
