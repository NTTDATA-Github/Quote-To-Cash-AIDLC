---
id: BE-35
title: The nav bar's "N open" conflict count is a hardcoded fixture, never wired to real data
category: backend
severity: High
source: strict end-to-end walkthrough (2026-12-26) — this is the "99+/135 hardcoded" count the user asked about at the very start of this engagement; FE-10 (closed) only fixed its cache-invalidation timing, never the fact that the number itself is fixture
---

# "135 open" never changes, on a freshly-seeded backend with zero conflicts

**Related**: [FE-10](../frontend/FE-10-nav-badge-invalidation.md) fixed a real, separate
bug (the badge waited up to 60s to refresh after resolving a conflict) but never touched
what the count itself comes from — closed correctly for its own narrow scope, but it left
this bigger gap standing, which is exactly what this ticket is for.

## Problem

Confirmed live and directly in code: on a backend just reseeded with zero conflicts (the
Conflicts page itself correctly shows "0 causes · 0 orders"), the nav bar still reads
**"135 open."** `ui/src/app/TopBar.tsx` reads `counts.data?.openConflicts` from
`queries.consoleCounts()`, whose real implementation
(`ui/src/data/api.ts:102`) is:

```ts
consoleCounts: () => respond(erpFx.consoleCounts),
```

— and `ui/src/data/fixtures/erpTypes.ts:14`:

```ts
export const consoleCounts: ConsoleCounts = { openConflicts: 135 };
```

A literal, hardcoded constant. It is not connected to the real `conflicts`/`conflictGroups`
query the Conflicts page itself uses, at all, in either direction.

## Why it matters

This is the exact thing flagged at the very start of this engagement ("in conflicts it
says 99+, it is hard coded right?") — confirmed true then, ticketed as FE-10, and still
true now, because FE-10 was correctly scoped narrower than the original question actually
was. Anyone watching this badge to judge whether there's a real backlog is being told a
number that cannot change no matter what the real conflict count does.

## Recommended fix

- Add a real, lightweight backend query for the open-conflict count (a count-only
  resolver, not the full `conflicts`/`conflictGroups` list payload, for a value that's
  polled every 60s per `refetchInterval: 60_000`).
- Wire `consoleCounts()` to call it for real, the same way `mapping/api.ts`'s `chat()`
  already carves out one real call inside an otherwise-fixture file — the established
  precedent for doing this incrementally rather than moving the whole file off fixtures.

## Acceptance criteria

- [x] The nav badge's count matches the real number of open conflicts, confirmed by
      comparing it against the Conflicts page's own "N causes · N orders" on the same
      data.
- [x] Resolving a conflict still updates the badge promptly (FE-10's own fix, unaffected).
- [x] A freshly seeded/empty backend shows no badge at all (today's `open > 0` guard
      already handles this correctly once the count itself is real).

## Resolution

Added a real, lightweight `openConflictCount: Int!` GraphQL query
(`src/api/graphql/operator/schema.py`'s `Query.open_conflict_count`) — the same "open"
definition `conflictGroups` itself uses (`conflict_service.list()` filtered by
`conflict_service.is_open`), just the count, not the full group payload, since this is
polled every 60s. Returns `0` for a role outside `BACK_OFFICE_ROLES` instead of raising,
matching `pendingApprovalCount`'s own precedent, so a polled nav badge never has to branch
on role itself (in practice every real role today is a back-office role, so this is a
future-proofing match to an existing convention, not a currently-reachable branch).

Wired `ui/src/data/api.ts`'s `consoleCounts` to call it for real — the exact carve-out
precedent `mapping/api.ts`'s `chat()` already established (one real GraphQL call inside an
otherwise-fixture file), not a wholesale move off fixtures. Removed the now-dead
`consoleCounts` fixture constant from `fixtures/erpTypes.ts` (its only caller was replaced).

Live-verified (2026-12-26), after restarting the API to pick up the new resolver: signed in
as `orderops1` (the real ORDER_OPS demo account) on the freshly-seeded dev stack — the
Conflicts page shows "0 causes · 0 orders" and the nav bar shows **no badge at all**
(today's `open > 0` guard correctly hides it at zero, matching real data instead of the old
`135` that could never go away). Confirmed the same `openConflictCount` query directly
returns `0` too. The nonzero case (badge count matching a real, induced conflict) is covered
by a new backend test instead of being induced live, since doing that live would mean
seeding and failing a real order through the dev stack — a new integration test,
`test_open_conflict_count_matches_the_real_number_of_open_conflicts`
(`tests/integration/test_conflicts_graphql.py`), creates two real failed deliveries and
asserts the query returns `2`, exactly matching how `conflictGroups`'s own existing test in
the same file already verifies grouping against the same fixtures.
