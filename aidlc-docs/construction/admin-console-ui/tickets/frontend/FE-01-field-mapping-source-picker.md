---
id: FE-01
title: Field Mapping has no way to choose a source field
category: Frontend
severity: High
source: UX Audit §4
---

# Field Mapping has no way to choose a source field

**Page/component**: Setup → ERP types → Field mapping, "Made from" — `ui/src/features/setup/erp-types/mapping/FieldDetail.tsx:71-85`

## Problem
Selecting an unmapped field (e.g. "Tracking number") and choosing a method like "Copy" changes the method label, but "Made from" still reads "No SAP field chosen yet" — no control anywhere (dropdown, search, clickable chip) lets the user actually pick which SAP field to map from. `field.sources` renders only as a read-only `<ul>`; there is no picker, select, or source-choosing control anywhere in the mapping feature folder.

## Why it matters
"Map this ERP field to our field" is the core verb of this screen. For any field that doesn't already come with a source from the fixture data, it currently cannot be done at all through this part of the UI.

## Recommended fix
Add a real source picker — a searchable list of the SAP fields available to map from — shown when "Copy," "Look up," or "Translate" is selected with no source chosen yet. The field sources list already exists in the data layer (`field.sources`); this is a UI-only addition against existing data, no new endpoint needed.

## Acceptance criteria
- [ ] Selecting "Copy," "Look up," or "Translate" with no source chosen shows a searchable field picker
- [ ] Picking a field updates "Made from" and the sample-result preview
- [ ] Saving persists the chosen source to the draft (existing save path)
