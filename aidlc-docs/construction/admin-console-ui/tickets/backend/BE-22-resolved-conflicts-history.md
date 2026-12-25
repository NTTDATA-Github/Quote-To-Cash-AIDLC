---
id: BE-22
title: No "resolved conflicts" history view — the Resolved tab is empty against the real backend
category: backend
severity: Low
source: flagged by BE-06's session while closing conflict grouping/bulk resolve
status: Closed (commit bb86b8a)
---

## Area

Conflicts page, Resolved tab (`ui/src/features/conflicts/`) vs. `Query.conflictGroups`
(`src/api/graphql/operator/schema.py`, added by BE-06).

## Problem

[BE-06](BE-06-conflict-grouping-bulk-resolve.md) built `conflictGroups` to aggregate
*open* conflicts only, matching every one of its acceptance criteria (which are about
grouping/bulk-acting on open conflicts). Once every conflict in a group is resolved or
dismissed, the group simply stops appearing — there is no query backing a "resolved
groups" history view. Against the real backend, the Resolved tab has nothing to show.

## Recommended fix

Decide whether this is wanted at all before building it — it's a reporting/audit view,
not a workflow gap (nothing is blocked without it; every individual resolution is
already recorded on the order's own history, per BE-06). If wanted, the simplest version
is a `resolvedConflictGroups` query using the same grouping logic
(`conflicts/domain/grouping.py`) over closed conflicts within a time window, rather than
a new stored concept.

## Acceptance criteria

- [ ] Decision recorded on whether a resolved-conflicts history view is worth building.
- [ ] If yes: a query returns resolved conflicts grouped the same way as `conflictGroups`.

## Resolution (2026-12-24)

**Decision**: worth building. It costs one small query reusing existing grouping logic
(no new stored concept, exactly as this ticket's own recommended fix anticipated), and
the UI's Resolved tab/filter already exists and already expects it — without this, that
tab is a dead end against the real backend (every resolved group vanishes from
`conflictGroups` the moment it's closed, with nothing to replace it on reload).

**Built**: `Query.resolvedConflictGroups(sinceDays: Int = 30) -> [ConflictGroupType]`
(`src/api/graphql/operator/schema.py`), reusing `group_open_conflicts` — confirmed
generic over whatever conflict list it's given, open or not, despite its name — over
conflicts whose `status` is `RESOLVED` or `DISMISSED` (a new `_CLOSED_STATUSES`
constant) and whose `resolvedAt` falls within the trailing `sinceDays` window (default
30, matching `conflictGroups`'s own style of a sensible default with an override). Each
group reuses `_conflict_group_to_gql` with an empty pending-approvals map, since a
resolved group has none by definition. A reporting/audit view, as the ticket called it —
it creates no new source of truth; every individual resolution is still recorded on the
conflict itself (`resolvedAt`/`resolution`/`resolvedBy`/`resolutionNote`, already
exposed by BE-06).

**Frontend wired** (unlike BE-20 — `conflicts` already has a real `graphqlApi`, selected
via `usesGraphql`, so this isn't new scope): `ui/src/data/conflicts/api.ts`'s
`graphqlApi.board()` now also calls a new `RESOLVED_CONFLICT_GROUPS_QUERY`
(`ui/src/api/queries/admin.ts`, same `CONFLICT_GROUP_FIELDS` shape as
`CONFLICT_GROUPS_QUERY`) and merges the results into `board.groups` via a new
`toResolvedGroup` mapper — built on `toGroup`, with `choices: []` (nothing left to
decide) and a real `outcome` (not fabricated) read off the group's most recently
resolved member conflict: its `resolution`/`resolvedBy`/`resolvedAt`/`resolutionNote`
when a person resolved or dismissed it, or "Delivered on a later attempt." when it closed
itself on a later successful retry (`resolution`/`resolvedBy` are both null on that path
— `ConflictService.close_for_order` never sets them, only `resolved_at` and a fixed
note — so the summary branches on that instead of guessing a resolver). This is exactly
the gap the existing `Status: Resolved` filter and `GroupDetail`'s `settled` check
(`ui/src/features/conflicts/board.ts`/`GroupDetail.tsx`) already expected a real backend
to fill — no UI component changed, only what feeds them.

**Verified**: `pytest src tests -q` clean (807 passed / 4 skipped — 3 new schema tests in
`tests/integration/test_conflicts_graphql.py`), `ruff check`, `mypy` (no new errors —
checked line-by-line against the pre-change file; `schema.py`'s and the test file's own
pre-existing mypy debt is unchanged), `lint-imports` (4 kept, 0 broken) all clean.
`cd ui && npm run check` clean (typecheck, eslint, stylelint, prettier, 97/97 vitest —
unchanged count, since this reused the existing GraphQL path with no new component).
