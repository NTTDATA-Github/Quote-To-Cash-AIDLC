---
id: BE-20
title: requestLimit/polling operational config for a connection
category: backend
severity: Low
source: BE-12's own scope — deliberately excluded from its acceptance criteria; flagged by the BE-12 session as a separate ticket
status: Closed (commit bb86b8a)
---

## Area

`ConnectionDetail.requestLimit` (max concurrent requests, in use) and `.polling` (batch
size, interval, backoff schedule for status checks) — operational configuration with no
backend field at all.

## Problem

`RetryPolicy`/`ErrorSettings` (`ui/src/data/types.ts:180-193`, part of BE-08's type
document) is the closest existing concept, but it's about error retries, not the
open-order status-polling cadence this wants — a genuinely separate concern BE-12
deliberately left out of its own acceptance criteria rather than conflating with it.

## Recommended fix

- Decide whether this belongs on `ErpInstance` directly (operational, per-connection) or
  as its own small config object, same shape question BE-12's Slice 1 already resolved for
  health/checks — likely the former, for consistency.
- `requestLimit`: a stored max-concurrent value plus a real in-use count read from
  whatever currently throttles (or doesn't) concurrent requests to a connection.
- `polling`: batch size, interval, and backoff schedule for `ReconcileSweeper`'s existing
  status-polling loop — this is config for a mechanism that already runs, not a new
  mechanism.

## Acceptance criteria

- [ ] A connection's request limit (configured max, real in-use count) is exposed.
- [ ] A connection's polling config (batch size, interval, backoff) is exposed and
      actually drives `ReconcileSweeper`'s cadence for that connection, not just stored.

## Related

- [BE-12](BE-12-connection-health-and-detail.md) — the sibling health/detail gaps this was
  split out from.
- [BE-08](BE-08-field-mapping-configuration-model.md) — `RetryPolicy`/`ErrorSettings`, the
  related-but-distinct error-retry concept.

## Resolution (2026-12-24)

Both acceptance criteria met, on `ErpInstance` directly (same shape choice BE-12's Slice 1
made for health/checks).

**`requestLimit` (configured max, real in-use count):**
- `ErpInstance.request_limit` (default 4, matching the UI's own fixtures) is a plain stored
  field, settable 1-20 (same range the UI's own form validates) via the new
  `setRequestLimit` mutation -> `ErpInstanceService.set_request_limit`.
- `in_use_requests` is a real, live count — never a fabricated or timer-derived value.
  `ErpInstanceService.track_request(erp_instance_id)` is a context manager that increments
  on entry and decrements on exit (even on an exception); `DeliveryHandler` holds it for
  exactly the duration of its one real `adapter.submit` call, and `ReconcileSweeper` holds
  it once per order for that order's own real adapter calls. Both accept an optional
  `request_tracker` callable (same optional-injected-callable shape as the existing
  `check_recorder`), wired in `composition.py` (both profiles, delivery and reconcile) to
  `erp_instances_checks.track_request`. Persisted via dedicated
  `increment_in_use`/`decrement_in_use` repository methods — an atomic `+1`/
  `GREATEST(n-1, 0)` `UPDATE` in Postgres, never a read-then-write of the whole row (same
  "never clobber a concurrent write" discipline as BE-12's `update_checks`), so a slow
  `update()` elsewhere can't stomp a live count.
  - Honest limitation, documented rather than silently assumed: this is real, not
    simulated, but it's an in-process count. It's exactly right for the memory profile
    (API and worker share one process) and for a single `worker` replica; a second
    replica's in-flight requests to the same connection aren't counted by this one's own
    reading. A cross-process total would need a Postgres-backed count instead of a plain
    column (e.g. row-level locking or a dedicated counter table) — not built, since nothing
    in the acceptance criteria asks for cross-replica aggregation, and every other
    concurrency concern in this codebase (e.g. `ErpInstanceLock`) is scoped to "safe", not
    "a single global number everyone agrees on".

**`polling` (batch size, interval, backoff — actually drives `ReconcileSweeper`'s cadence):**
- `ErpInstance.polling` is a `PollingConfig` (`batch_size`, `every_minutes`,
  `older_than_days`, `older_every_hours`) — defaults exactly match
  `ui/src/data/connections/fixtures.ts.standardPolling` (50 / 15 / 14 / 2), so an existing
  connection (persisted `polling` starts as `{}`) reads identically to a freshly registered
  one.
- `ReconcileScheduler` (`src/worker/scheduler.py`) now reads each connection's own
  `polling` off the full `ErpInstance` (the `erp_instances_provider` callable's return type
  changed from a list of ids to the full objects) and tracks two independent per-connection,
  per-tier due times (`fresh`/`stale`) against an injected `clock`. On each `run_once` tick:
  a connection's fresh open orders (one query via `open_orders_provider`, now returning
  `(erp_order_id, created_at)` so the two tiers can be told apart) are swept, batched to
  `batch_size`, once `every_minutes` has elapsed since its last fresh sweep; an order still
  open past `older_than_days` moves to the slower `older_every_hours` cadence instead,
  tracked and due-checked separately so a connection with a backlog of old orders doesn't
  starve its own fresh ones of a normal-cadence sweep. `run_once`'s own call frequency
  (`settings.reconcile_interval_seconds`, via `run_forever`) is still the scheduler's tick
  resolution — a connection's own interval can only make it sweep *less* often than that
  tick, never more often (documented in the module docstring).
- `worker/main.py`'s `_open_orders_provider` now selects `created_at` alongside
  `erp_order_id` (same query, one more column) and the `erp_instances_provider` lambda
  passes `container.erp_instances.list_active` directly instead of mapping to bare ids.
- GraphQL: `ErpInstanceType.polling` (`PollingConfigType`: `openOrders` — a live count via
  a new `_open_order_count` helper reusing the same terminal-states tuple
  `worker/main.py`'s own sweep query uses — plus the four stored fields) and
  `.requestLimit` (`RequestLimitType`: `maxConcurrent`, `inUse`).

**Migration**: `0035_erp_instance_request_polling` — additive, `request_limit` (default 4),
`in_use_requests` (default 0), `polling` (default `'{}'`, filled in by the application
layer's own `PollingConfig` defaults on read). Not run against this session's shared
Postgres instance — it's being migrated concurrently by another worktree session to an
unrelated revision (`0035_erp_override_versions`, not in this branch's history at all);
running it here would collide with that session's work. The migration is correct and
chains cleanly on this branch's own history (`alembic heads` resolves to exactly one head,
this one, from `0034_reseller_status_email`) and is otherwise ready to apply.

**Deliberately left out of scope**: wiring the Connections UI to these new real fields.
`ui/src/data/connections/api.ts`'s `connectionsApi` is *unconditionally* `fixtureConnectionsApi`
today (no `usesGraphql` branch exists for this module at all — confirmed by grep, and by
`registerErpInstance`/`updateErpInstance`'s own GraphQL mutations already existing unused in
`admin.ts`) — BE-12's own resolution already flagged wiring the whole Connections/Request
Tester pages to real GraphQL as "its own frontend ticket regardless", a boundary this ticket
doesn't cross either. The UI's existing `RequestLimitPanel`/`describeLimit`/`describePolling`
already read and display exactly this shape against the fixture store, so the feature stays
demoable (fixture-backed) today and is immediately wireable once that frontend ticket exists
— no backend field is missing or misshapen for it.

**Verified**: `pytest src tests -q` clean (804 passed / 4 skipped, up from the 791/4
baseline — 13 new tests: 6 in `test_scheduler.py` replacing 3 rewritten ones, 8 in
`test_instances.py`, 1 each in `test_delivery.py`/`test_reconcile.py`), `ruff check`,
`mypy` (no new errors beyond this branch's pre-existing ones, checked line-by-line),
`lint-imports` (4 kept, 0 broken) all clean. Not verified live against a real browser/ERP
(no reachable Docker/browser in this environment) — same honest gap the ticket's own
`register_erp_instance`/`update_erp_instance` mutations already have no schema-level test
for; covered instead by unit tests at the application-service and scheduler layers, plus a
full-suite regression run.
