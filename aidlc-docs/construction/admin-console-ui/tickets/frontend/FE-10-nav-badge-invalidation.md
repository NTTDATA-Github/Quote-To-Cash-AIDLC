---
id: FE-10
title: Nav badge doesn't update after resolving conflicts
category: Frontend
severity: Medium
source: UX Audit §11
status: Closed (commit 4181d45)
---

# Nav badge doesn't update after resolving conflicts

**Page/component**: Main nav "Conflicts" count — `ui/src/app/TopBar.tsx:38-39`, data in `ui/src/data/queries.ts:17-18` and `ui/src/data/fixtures/erpTypes.ts:14`

## Problem
Resolving a conflict cause correctly updates the Conflicts page itself, but the nav badge reads a separate query (`consoleCounts`), refetched only on a 60-second interval and never invalidated by the resolve mutation. It isn't reading from the same data as the page showing it.

## Why it matters
The one number a user glances at from anywhere in the app to gauge "how much is left" stops being trustworthy the moment they act on any of it. This would still leave the badge visibly lagging by up to 60 seconds against a real backend, not just in this sample environment.

## Recommended fix
Invalidate (or derive) the nav count from the same conflicts query the page itself uses, rather than a separate, independently-fetched count.

## Acceptance criteria
- [ ] Resolving a conflict (of any size) updates the nav badge immediately, not after up to 60 seconds

## Resolution (2026-12-24)

Resolving a conflict invalidates the nav badge's own query instead of waiting up to 60s. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
