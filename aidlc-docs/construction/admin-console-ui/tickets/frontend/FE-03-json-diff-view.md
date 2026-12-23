---
id: FE-03
title: Build the missing JSON (advanced) view for an ERP type's draft
category: Frontend
severity: High
source: UX Audit §5
---

# Build the missing JSON (advanced) view for an ERP type's draft

**Page/component**: `/setup/erp-types/sap-s4/json`; linked from ERP type Overview's assistant box, Field Mapping's chat panel, Overview's Versions list, and Field Mapping's formula explanation

## Problem
Two of the three "assistant" boxes (Overview's and Field Mapping's), plus two other in-page links, all point to this page as the way to review a drafted change in detail — but it renders only "This screen is designed but not built yet."

## Why it matters
For a draft that's meant to be reviewed before approval (see BE-01), there's currently no way to see its exact contents through any of the four paths that promise one.

## Recommended fix
Ship a minimal read-only JSON/diff view for an existing type's draft, built against the draft data that already exists in the mock store — no new backend endpoint required for a first version.

## Acceptance criteria
- [ ] `/setup/erp-types/:id/json` renders the draft's current JSON content, not a stub
- [ ] All four existing links that point here (two assistant boxes, Versions list, formula explanation) land on working content
