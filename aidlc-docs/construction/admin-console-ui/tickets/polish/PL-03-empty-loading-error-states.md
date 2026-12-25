---
id: PL-03
title: Shared empty, loading, and error-state components (replace ad hoc plain text)
category: Polish
severity: High
source: UI/UX polish-pass audit (2026-12-24), observed directly on /conflicts
status: Closed (commit 8e62524)
---

# Shared empty, loading, and error-state components

**Related**: needs [PL-01](PL-01-design-foundations.md)'s spacing tokens; feeds into
[PL-07](PL-07-iconography-and-table-polish.md)'s icon set.

## Problem

Signed in live and filtered `/conflicts` down to zero results: the entire response is one
plain sentence, "No conflicts match these filters.", in default body text, with nothing
else on an otherwise-empty page — no icon, no suggestion to clear filters, no visual
distinction from a normal row of data. A grep across `ui/src/features` for similar
no-results copy ("No conflicts", "no orders", "Nothing") suggests this is the same
unstyled plain-text pattern repeated per-feature rather than one shared component — each
screen that can be empty rolled its own one-line message.

Separately, confirmed by reading the data layer (`ui/src/data/*/api.ts`, built around a
`setTimeout`-backed mock client and now partially real GraphQL per FE-19/BE-0x tickets):
there's no evidence of a shared loading-skeleton pattern either — screens either render
instantly from a resolved fixture or, once wired to real GraphQL, presumably show nothing
distinctive while a query is in flight. The same goes for error states: a failed query
today likely surfaces as a thrown error or a blank area rather than a designed "this
didn't load, here's why, here's how to retry" state.

## Why it matters

Empty, loading, and error states aren't edge cases in this product — they're common,
everyday states. A newly connected ERP with no conflicts yet, a freshly added subsidiary
with no resellers, a first-time setup with nothing configured: these are *good* states
(nothing's wrong) that currently look like the screen forgot to finish rendering. A
polished product treats "there's nothing here yet" as a real, designed moment — Notion,
Linear, and Stripe's dashboard all do this with a consistent icon + short message + a
clear next action, not a single sentence in the same type style as a table cell.

## Recommended fix

Build three small shared components (likely in `ui/src/components/`, alongside the
existing `Panel`/`Table`/`Facts` components) and roll them out screen by screen:

- **`EmptyState`**: icon (from PL-07's standardized set) + short heading + one line of
  explanation + an optional primary action (e.g. "Clear filters", "Add subsidiary"). Use
  it everywhere a list/table currently renders a bare "No X" sentence.
- **Loading skeleton**: a shared shimmer/skeleton block shaped like the content it's
  replacing (a table-row skeleton for `Table`, a card skeleton for detail panels), shown
  while a real GraphQL query is in flight — this becomes more visibly necessary as more
  domains move off instant fixtures per the backend backlog.
- **`ErrorState`**: icon + "Something didn't load" + the underlying error detail
  collapsed behind a disclosure (operators troubleshooting a connection will want the
  real error; a first-time user doesn't need it in their face) + a retry action.

Don't try to cover every possible empty/error scenario in this one ticket — ship the three
components and convert the highest-traffic screens (Conflicts, Orders, Subsidiaries,
Resellers) first; the rest can adopt them opportunistically as those screens are touched.

## Acceptance criteria

- [ ] A shared `EmptyState` component exists and replaces the plain-text empty message on
      at least Conflicts, Orders, and Subsidiaries.
- [ ] A shared loading-skeleton pattern exists and is used by at least one real
      GraphQL-backed screen's loading state.
- [ ] A shared `ErrorState` component exists, with the raw error detail available but not
      shown by default.
- [ ] All three use PL-01's spacing/radius tokens and PL-07's icon set once available (fine
      to ship with a reasonable icon choice now and swap later rather than block on PL-07).

## Resolution (2026-12-25)

Shipped `EmptyState`/`ErrorState`/`Skeleton` (`TableSkeleton`/`CardSkeleton`) in
`ui/src/components/`, wired `Feedback.tsx`'s shared `QueryState` to use `ErrorState` with
real refetch-wired retry everywhere, and converted Conflicts, Orders, and Subsidiaries
(both no-matches and no-data-yet cases) per the acceptance criteria. Icons are the
existing Unicode-glyph convention already used by `Badge` — no icon library exists in the
codebase yet; swappable once PL-07 lands, exactly as the ticket anticipated. Resellers and
Connections have the identical plain-text pattern and are easy follow-ups, left for later
per "convert the highest-traffic screens first, the rest opportunistically." Commit
`8e62524`.
