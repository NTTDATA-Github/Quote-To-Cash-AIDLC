---
id: DS-04
title: Raw internal IDs shown as prominent header metadata
category: Design
severity: Low
source: UX Audit §22
status: Closed (commit 4181d45)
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

## Resolution (2026-12-24)

Raw IDs on Subsidiary/Reseller/Order detail moved behind a `CopyId` disclosure instead of full-weight header text. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
