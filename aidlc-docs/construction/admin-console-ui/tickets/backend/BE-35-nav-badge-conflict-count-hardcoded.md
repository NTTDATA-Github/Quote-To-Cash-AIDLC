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

- [ ] The nav badge's count matches the real number of open conflicts, confirmed by
      comparing it against the Conflicts page's own "N causes · N orders" on the same
      data.
- [ ] Resolving a conflict still updates the badge promptly (FE-10's own fix, unaffected).
- [ ] A freshly seeded/empty backend shows no badge at all (today's `open > 0` guard
      already handles this correctly once the count itself is real).
