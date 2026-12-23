---
id: FE-04
title: Connect-an-ERP wizard's ERP picker omits Odoo
category: Frontend
severity: High
source: UX Audit §6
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
