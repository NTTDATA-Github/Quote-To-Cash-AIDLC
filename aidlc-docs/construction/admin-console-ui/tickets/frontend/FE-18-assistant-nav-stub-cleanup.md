---
id: FE-18
title: "\"Assistant\" nav stub and nested `<main>` on the JSON stub"
category: Frontend
severity: Low
source: UX Audit §23
status: Closed (commit 4181d45)
---

# "Assistant" nav stub and nested `<main>` on the JSON stub

**Page/component**: Main navigation `/assistant`; `/setup/erp-types/sap-s4/json`

## Problem
"Assistant" sits in the primary nav on every page and always renders only "This screen is designed but not built yet," with an internal design-file path shown as if it were user-facing. Separately, the JSON (advanced) stub's accessibility tree nests a `<main>` landmark inside the page's own `<main>` — two competing "main content" landmarks on one page.

## Why it matters
A primary nav item that's always a dead end invites a click it can't reward, and momentarily reads as a real error. The nested `<main>` leaves a screen-reader user unsure which region is actually the main content.

## Recommended fix
Remove or clearly mark the "Assistant" nav entry as in-progress. Fix the duplicate `<main>` by rendering the stub placeholder inside a `<div>` or `<section>`, not its own `<main>` — this likely affects every unbuilt-stub page, not just this one, so check the shared stub component.

## Acceptance criteria
- [ ] "Assistant" nav entry no longer leads to a bare, unexplained dead end (removed, marked in-progress, or built)
- [ ] No page has two nested `<main>` landmarks

## Resolution (2026-12-24)

Removed the dead-end Assistant nav entry and fixed the JSON stub's nested `<main>` landmark. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
