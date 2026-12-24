---
id: BE-06
title: Operator schema has no conflict grouping, bulk resolution, or connection-wide incidents
category: backend
severity: High
source: schema-gap-analysis (ui/src/data/conflicts/types.ts vs src/api/graphql/operator/schema.py)
status: Closed (commit 56e069c)
---

## Closed

All four acceptance criteria pass, each verified by both automated tests and a live
in-browser check against the real backend (real Odoo, real Keycloak tokens): the
`conflictGroups` cause-grouping query, `bulkResolveConflicts`/`bulkRetryConflicts` with
explicit ids and per-id outcomes, `connectionIncidents` built on BE-12's
`ErpInstance.health`, and approval-gated resolution as a fourth `conflict_resolution`
kind on BE-01's `ApprovalRequest` primitive. The Conflicts page is wired to real GraphQL.

One known gap flagged, not fixed here: the Resolved tab is empty against the real
backend, since `conflictGroups` only aggregates *open* conflicts (matching every AC,
which is scoped to open-conflict grouping/bulk actions) — once a group's conflicts are
all closed it simply stops appearing, with no "resolved groups" history view. Tracked as
[BE-22](BE-22-resolved-conflicts-history.md).

## Area

Conflicts (`ui/src/data/conflicts/types.ts`) vs. the existing operator GraphQL schema
(`OrderConflictType` in `types.py:126-157`; `Query.order_conflicts` and
`Mutation.resolve_conflict`/`assign_conflict`/`retry_delivery` in
`src/api/graphql/operator/schema.py:523-544,950-1009`).

## Problem

The revamped Conflicts page is built around a **grouped-by-cause** model
(`ConflictGroup`, `ConflictBoard` in `conflicts/types.ts:46-84`): many orders sharing one
cause, subsidiary and connection are shown as a single card with an `orderCount`, a shared
`explanation`/`erpSaid`, and a set of `choices` (each with a `kind` of
`"resolve" | "wait" | "approval"`) that act on the whole group at once — e.g. the audit's
§7 finding describes resolving 128 orders in one action.

The existing backend has no such aggregate. `OrderConflictType` is one row per
`order_id`/`conflict_id`, `order_conflicts(status)` returns a flat list filtered only by
status, and `resolve_conflict` takes exactly one `conflict_id`. A UI built against this
schema would have to resolve 128 orders with 128 separate mutation calls, with no shared
cause identity to group them by in the first place — the "cause" grouping shown in the
mock data doesn't exist as a queryable concept on the backend at all. Note also that one of
the mock `choices` ("Retry 128 orders") maps to `retry_delivery` (one order at a time,
`schema.py:996-1009`), not to `resolve_conflict` — a bulk action here needs to cover both
mutations, not just resolution.

Two more concepts the UI models have nothing backing them on the backend:
- `ChoiceKind: "approval"` — a resolution that needs a second person's sign-off before it
  takes effect. `resolve_conflict` always applies its `resolution` immediately; there's no
  pending/approval state for a conflict resolution. (Same underlying gap as BE-01.)
- `ConnectionIncident` (`conflicts/types.ts:71-75`) — a connection-wide banner ("can't sign
  in, N orders waiting") separate from the per-order conflict list. There is no stored
  field this could read from: `ErpInstance.status` is only `ACTIVE | PAUSED`
  (`src/modules/reference/erp_instances/domain/models.py:20-21`) — "can't sign in" /
  "unreachable" is never persisted, only checked live and on demand
  (`test_erp_endpoint`). Surfacing this as a standing incident needs either a polled health
  status stored per instance, or deriving it from a run of stuck/retrying orders against
  that instance — either way, new state, not a filter on an existing field.

## Why it matters

This is the schema work the revamped Conflicts page actually needs before it can be wired
to anything real. Without it, the frontend's bulk-resolve and grouped-cause UI (FE-05,
already written) has no backend action to call that matches its own shape.

## Decisions (2026-12-24): both open questions are now resolved by closed tickets

- **`"approval"`-kind choice reuses BE-01's workflow directly.** BE-01 (closed) built a
  generic `ApprovalRequest` primitive with a `kind -> applier` map, already extended once
  by BE-09 (`subsidiary_move`) and about to be extended again by BE-21
  (`connection_override`). Add `conflict_resolution` as a fourth kind rather than building
  a second approval mechanism — same pattern, same primitive.
- **Connection incidents build directly on BE-12's `ErpInstance.health`.** BE-12 Slice 1
  (closed) already built the computed health value (`working | cant_sign_in |
  unreachable | not_live | paused`) backed by real, stored check results — the
  poll-and-store-vs-derive-on-read question this ticket originally raised is settled by
  that work. A connection incident is just: for each `ErpInstance` whose health isn't
  `working`, how many orders are blocked behind it — a join against the existing order
  state, not new per-instance state.

## Recommended fix

- Add a cause-grouping query (e.g. `conflictGroups`) that aggregates open conflicts by
  `(category, reason, subsidiary_id, erp_instance_id)` — `category` alone would lump
  unrelated "unrecognised" conflicts together even though a `ConflictGroup` card shows one
  shared `erpSaid` message, so a normalized form of `reason` needs to be in the key too,
  not just `category`. Note `subsidiary_id`/`erp_instance_id` aren't fields on
  `OrderConflictType` itself (`types.py:126-157`) — they'd be joined through `order_id` to
  `OperatorOrder.parties.subsidiary_id` / `.owning_erp_instance_id`, so this grouping query
  needs that join, not a filter on `OrderConflictType` alone. (Contrast with
  `setConflictSeverityRule`, which keys urgency on `category` only — a coarser, unrelated
  setting, not a precedent for this grouping key.)
- Add bulk actions that take the **explicit list of ids** the operator is looking at, the
  same way `resendDeadLetters`/`purgeDeadLetters` already do and for the same reason
  (`schema.py:1019-1021`: "never a cluster id — state can change between a page load and a
  click"). A `groupId` computed from a point-in-time query result has exactly that same
  staleness problem; pass the group's conflict ids instead, and return a per-id outcome.
  Cover both actions the mock `choices` need: bulk resolve (wrapping `resolve_conflict`)
  and bulk retry (wrapping `retry_delivery`).
- Connection incidents: build on `ErpInstance.health` directly (decided above) — a join
  from non-`working` connections to their blocked order count, not new per-instance state.
- Approval-gated resolution: add `conflict_resolution` as a new kind on BE-01's
  `ApprovalRequest` primitive (decided above).

## Acceptance criteria

- [ ] A query returns conflicts grouped by cause + subsidiary + connection, with an order
      count and enough detail to render a `ConflictGroup` card without a second round trip
      per order.
- [ ] A bulk-resolve and a bulk-retry action each take explicit ids (not a group id) and
      report a per-id outcome, matching the dead-letter actions' pattern.
- [ ] A query reports, per ERP connection, how many orders are blocked behind a sign-in or
      reachability failure, built on BE-12's `ErpInstance.health`.
- [ ] Approval-gated conflict resolution goes through BE-01's `ApprovalRequest` primitive
      as a new `conflict_resolution` kind, not a second mechanism.

## Related

- [FE-05](../frontend/FE-05-bulk-resolve-confirmation.md) — the frontend confirmation step this unblocks.
- [BE-01](BE-01-approval-workflow-auth.md) — shares the same "waiting for approval" state machine.
- [BE-12](BE-12-connection-health-and-detail.md) — the connection-health gap behind `ConnectionIncident`.
