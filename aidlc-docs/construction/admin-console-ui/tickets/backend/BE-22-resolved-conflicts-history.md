---
id: BE-22
title: No "resolved conflicts" history view — the Resolved tab is empty against the real backend
category: backend
severity: Low
source: flagged by BE-06's session while closing conflict grouping/bulk resolve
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
