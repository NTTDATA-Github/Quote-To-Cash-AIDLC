---
id: FE-06
title: "\"Search or ask\" box does nothing at all"
category: Frontend
severity: High
source: UX Audit §8
---

# "Search or ask" box does nothing at all

**Page/component**: Main nav search box — `ui/src/app/TopBar.tsx:100`

## Problem
Every page shows a "Search or ask" box with a "Ctrl K" badge. Typing a query and pressing Enter does nothing; Ctrl+K does nothing. The input itself is a completely bare, uncontrolled `<input>` with no `onChange`, `onKeyDown`, or `onSubmit` — no keyboard-shortcut handling exists anywhere in the codebase either.

## Why it matters
This is the single most prominent, cross-page affordance in the product, labelled as if it does two things and backed by a keyboard shortcut badge. A user who tries any of the three ways to use it gets total silence, with no indication it isn't built yet.

## Recommended fix
As a first pass, wire up basic functional search over data the frontend already has (navigate to a matching order, connection, subsidiary, or reseller by name/ID) and make Ctrl+K focus the box. Treat the "ask" half (natural-language queries) as a separate, backend-dependent effort — see BE-03. If neither is feasible short-term, remove the box and its badge until one exists, rather than leave it live and non-functional.

## Acceptance criteria
- [ ] Typing a known order/connection/subsidiary/reseller name or ID and pressing Enter navigates to it
- [ ] Ctrl+K focuses the search box
- [ ] If search isn't shipped in the same pass, the box and its "Ctrl K" badge are removed rather than left silently broken
