---
id: DS-04
title: Raw internal IDs shown as prominent header metadata
category: Design
severity: Low
source: UX Audit §22
---

# Raw internal IDs shown as prominent header metadata

**Page/component**: Subsidiary detail ("Subsidiary `oc_1b7e40c2d913`"), Reseller detail ("`tnt_demo`" under the name), Orders detail ("Our order `ord_b6cea829ac44`")

## Problem
All three pages show a database identifier at the same visual position as genuinely useful metadata, with nothing explaining what it is.

## Why it matters
A non-technical reader has no use for `oc_1b7e40c2d913` or `tnt_demo`, and nothing distinguishes it from information they do need, like a status or a date — it just reads as clutter or as a typo.

## Recommended fix
Move the raw ID behind a "copy ID" affordance (an icon or a details disclosure) instead of showing it inline in the header on every page that has one.

## Acceptance criteria
- [ ] Raw IDs are no longer shown at full visual weight in the header on Subsidiary detail, Reseller detail, and Orders detail
- [ ] A copy-ID action is still available for anyone who needs the raw value (support, debugging)
