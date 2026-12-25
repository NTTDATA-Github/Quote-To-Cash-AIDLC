---
id: FE-06
title: "\"Search or ask\" box does nothing at all"
category: Frontend
severity: High
source: UX Audit §8
status: Closed (commit c8ce15c)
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

## Resolution (2026-12-24)

Search was shipped in this pass (paired with BE-03), so the box stays. "Ask" was *not*
built — see BE-03's resolution notes for why (FE-14, which would settle the shared
assistant-box interaction pattern, hasn't started; building a fourth bespoke pattern for
"ask" now was judged worse than shipping real search today and deferring "ask"). The box
still reads "Search or ask" and keeps its "Ctrl K" badge; typing and submitting only ever
does the literal search half, honestly.

**What changed:**

- `ui/src/app/TopBar.tsx`'s bare, uncontrolled `<input>` is replaced by a new
  `ui/src/app/SearchBox.tsx` component: a controlled, debounced (150ms) combobox with a
  ranked dropdown (↑/↓ to move, Enter to go, Escape/outside-click to close), wired to the
  five entity types BE-03 indexes (order/connection/subsidiary/reseller/conflict). An
  honest "No matches for…" empty state replaces total silence. Document-level Ctrl+K
  (and Cmd+K on Mac) focuses and selects the box from anywhere, including off the input.
- `ui/src/data/search/` (new, dual-mode like every other domain in this app):
  `api.ts` calls BE-03's real `globalSearch` GraphQL query when `VITE_DATA_SOURCE=graphql`;
  in fixture mode it composes each domain's own already-public `xApi`
  (`ordersApi`/`connectionsApi`/`subsidiariesApi`/`resellersApi`/`conflictsApi.board()` —
  never their raw fixtures directly) and ranks the combined list with `rank.ts`'s
  `rankMatches`, a TS stand-in that mirrors the backend's `src/shared/search.py` scoring
  (exact/prefix/substring/fuzzy) so fixture-mode search behaves the same way real search
  will.
- Navigation targets: `/orders/$orderId`, `/setup/connections/$connectionId`,
  `/setup/subsidiaries/$subsidiaryId`, `/setup/resellers/$resellerId`. A "conflict" match
  lands on `/conflicts` (the queue) rather than a specific conflict/group — no stable
  per-conflict route exists today (see BE-03's resolution notes); this is an honest
  simplification, not a silent failure.
- `ui/src/app/TopBar.module.css`'s now-unused `.search`/`.searchInput`/`.kbd` rules moved
  into the new `SearchBox.module.css`, scoped to the component that owns them.

**Deliberately left out**: "ask" (see above); a visible entity-type icon/badge per
dropdown row (the subtitle text, e.g. "Order · Acme Resellers", already conveys it); a
dedicated route for one conflict.

Tested in `ui/src/data/search/rank.test.ts` (8 cases, mirroring the backend's
`test_search.py`) and `ui/src/app/SearchBox.test.tsx` (4 cases: finds-and-navigates for
an order, finds-and-navigates for a connection, honest empty state, Ctrl+K focus).
Verified clean: `npm run check` (typecheck, eslint, stylelint, prettier, vitest) —
109/109 tests (97 baseline + 12 new), 0 lint/stylelint/format errors.
