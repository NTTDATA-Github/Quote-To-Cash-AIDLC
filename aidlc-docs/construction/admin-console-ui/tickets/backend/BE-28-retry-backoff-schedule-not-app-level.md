---
id: BE-28
title: Error Handling's retry/backoff schedule is stored but delivery retry timing isn't app-level
category: backend
severity: Medium
source: BE-27's own resolution — explicitly flagged as separate, structural work, never actually filed as its own ticket until now (2026-12-25 README reconciliation)
status: Closed (uncommitted as of 2026-12-25 — coordinator to add the commit hash once committed) — app-level RetrySweeper/RetryScheduler built per the decided design; see Resolution below
---

# Retry/backoff schedule has no app-level mechanism to apply it to

**Related**: [BE-27](BE-27-error-retry-settings-not-enforced.md) wired the Error Handling
tab's error-*action* rules (retry vs. reject, by status/message) into real delivery, but
explicitly left the retry/backoff *schedule* (`RetryPolicySpec`'s `schedule_minutes`/
`then_every_minutes`/`give_up_after_hours`) out, for a structural reason given in full
there.

## Problem

`order-delivery`'s retry timing isn't decided by application code today.
`DeliveryHandler.handle()` (`src/modules/integration/erp/application/delivery.py`) calls
`mark_retrying(attempt=1, next_retry_at="")` — a hardcoded, non-incrementing attempt
count — and raises `DeliveryRetry` so the message queue redrives it. The actual schedule
(`maxReceiveCount = 5`, exponential backoff between attempts) is fixed infrastructure
config on the `order-delivery.fifo` queue itself, not something any Python code reads
per `erp_type` or per order.

`RetryPolicySpec` describes a far richer, per-`erp_type` schedule than "5 attempts,
queue-fixed backoff." An operator can fill in this schedule on the Error Handling tab
today and it changes nothing — not because it's unwired by oversight, but because there's
no app-level mechanism for it to plug into yet.

## Why it matters

Same shape as BE-27's own motivating problem: the screen looks complete and editable, but
an operator who sets a custom retry schedule here, believing it governs retries, is wrong,
with nothing telling them so.

## Recommended fix

Making this real needs the delivery path to stop delegating retry timing entirely to the
queue's redrive policy and instead track a real attempt count and compute its own
`next_retry_at` from the live `RetryPolicySpec` — a different retry mechanism (an
app-level scheduler, or a delayed-redelivery primitive the queue can honor) than "fixed
queue redrive policy." This is real infrastructure/architecture work, not a wiring
follow-on: decide first whether the queue-redrive design is being replaced or
supplemented, since that changes the shape of the fix.

## Acceptance criteria

- [x] A decision is recorded on the mechanism (app-level scheduler vs. a redelivery
      primitive the queue itself supports) before building either.
- [x] A saved, approved Error Handling document's retry/backoff schedule measurably
      changes real delivery's retry timing (attempt count and delay), not just storage.
- [x] With no approved schedule for an `erp_type`, delivery's current fixed-queue-redrive
      behavior is unchanged.

## Resolution (2026-12-25)

**Mechanism decision (pre-made by the coordinating session, recorded here): an app-level
periodic sweep, the same shape as `ReconcileSweeper`/`ReconcileScheduler` — a real attempt
count and computed `next_retry_at` on the order itself, consulted from the live
`RetryPolicySpec`, with a worker-side sweep redriving what's due. Not a replacement for the
queue's own redrive — that stays the behavior for every `erp_type` with no approved
schedule.**

### `TypeDocumentService.get_live_retry_policy(erp_type) -> RetryPolicySpec | None`

Same live-only, type-level-only rule as `get_live_error_rules` (BE-27): reads
`_live_content`, never a draft. Returns `None` both when nothing's been approved for this
`erp_type` AND when an approved document's `retry.schedule_minutes` is empty (an operator
who touched only Field Mapping/Status Rules/Error Handling's rules still gets the
all-default `RetryPolicySpec` — nothing to compute a delay from) — either way, delivery
falls back to the queue's own fixed redrive, unchanged. No seed/migration data ships a
live schedule, so every existing `erp_type` keeps today's behavior with zero config
changes.

### `DeliveryHandler`'s transient branch

- No policy (the overwhelming majority of `erp_type`s, forever, unless an operator
  approves one): `mark_retrying(1, "")` + `raise DeliveryRetry` — byte-for-byte what it
  was before this ticket.
- A policy exists: reads the order's real current attempt count
  (`OrderReader.read_retry_attempt`, new — reads straight off the aggregate via the
  repository, never the eventually-consistent projection, so it's always current),
  computes the next delay from `RetryPolicySpec.schedule_minutes`/`then_every_minutes`
  (`_retry_delay_minutes`, a pure function), calls `mark_retrying` with the real attempt
  and an absolute `next_retry_at` ISO timestamp, and **returns without raising** — raising
  too would let the queue's own fixed redrive race the schedule, retrying twice on two
  different cadences.
- Past `give_up_after_hours`: rejects (`erp_retries_exhausted`) instead of scheduling
  another attempt — surfaces to conflicts/ops rather than retrying forever or silently
  going quiet.
- ponytail: give-up timing is approximated from attempts-past-schedule ×
  `then_every_minutes`, not a stored first-failure timestamp (this order's own elapsed
  time during the `schedule_minutes` phase isn't counted) — flagged in
  `_retry_delay_minutes`'s own docstring, with the upgrade path named (a
  `retry_first_failed_at` field, same shape as the `retry_next_retry_at` one this ticket
  did add).

### `Order` aggregate

- `retry_next_retry_at: str` (new field, alongside the existing `retry_attempt`) —
  `_apply_OrderRetrying` now stores it, `snapshot_state`/`restore` carry it (with `.get()`
  so an old snapshot without the key restores as `""`, unchanged default).
- `_apply_OrderReadyForDelivery`: resets `retry_attempt`/`retry_next_retry_at` to 0/`""`
  **unless** the order was `RETRYING` with a non-empty `retry_next_retry_at` — the one
  case that means "the scheduled sweep just redrove this," which must continue the same
  attempt sequence, not restart it. Anything else reaching here (a fresh submission, or an
  operator's manual "Retry" after a reject or a give-up) starts fresh, as it always did.

### `RetrySweeper` (`src/modules/integration/erp/application/retry_sweep.py`) +
`RetryScheduler` (`src/worker/retry_scheduler.py`, new `"retry"` worker role)

Same split as reconcile's own sweeper/scheduler pair: `RetrySweeper` is profile-agnostic
application logic (given order ids, re-checks each on the real aggregate — never trusts
the scan that found them — then calls the existing `retry_delivery()` and saves, catching
`OrderInvalidTransition`/`ConcurrencyError` per order so one stale or racing order never
stops the rest); `RetryScheduler` is the postgres-only periodic driver, ticking every 30s
(not `RECONCILE_INTERVAL_SECONDS`'s 900s default, which would flatten a minute-scale
schedule) and scanning `orders` directly (`state = 'RETRYING' AND next_retry_at <= now()`,
`LIMIT 200`) — a new `next_retry_at` column (migration `0040_order_next_retry_at`,
indexed, `NULL` for every existing row and any order with no live schedule) that
`projector.py` now persists from `OrderRetrying` (both the postgres and in-memory
projection stores, so `OrderProjector`'s duck-typed reuse across both profiles keeps
working). ponytail: no cross-replica lock on this scan (unlike `ReconcileScheduler`'s own
`PostgresErpInstanceLock`) — two replicas could pick up the same order_id in one tick;
harmless, since the loser's `repository.save` just raises `ConcurrencyError`, caught and
skipped. Add a lock only if the wasted work or log noise ever actually matters.

### Verification

- `test_retry_schedule.py` (new, 6 tests): `DeliveryHandler` + the real `Order` aggregate
  + `RetrySweeper`, wired together over a real in-memory event-sourced repository (not
  fakes standing in for the aggregate) — first failure schedules the first interval with
  the real attempt count; no live policy leaves today's behavior byte-for-byte unchanged
  (and still raises `DeliveryRetry`); a sweep redrive followed by a real second submit
  reaches `SENT_TO_ERP`; a second failure uses the schedule's next interval; exceeding
  `give_up_after_hours` rejects instead of retrying forever; the sweep skips an order with
  no scheduled `next_retry_at` (the no-policy case) entirely.
- `test_live_delivery.py` (+4 tests): `get_live_retry_policy`'s own live/draft/no-document/
  empty-schedule rules, mirroring the existing `get_live_error_rules` tests.
- Full suite: `pytest src tests` (820 passed, up from 810), `ruff check`, `lint-imports`
  (all 4 contracts still kept — in particular "Sales does not import integration," which
  shaped where the `RetryPolicySpec`-consuming logic could live).
- Not live-verified against a running stack: this needs a real schedule approved on a
  real ERP type, a real transient failure, and the worker's `"retry"` role actually
  running with `RECONCILE_INTERVAL_SECONDS`-scale patience — a shared dev stack isn't a
  safe or practical place to force that end-to-end (see BE-29's own note on why this
  session didn't restart it). The mechanism is unit-proven above, including the exact
  wiring (`composition.py`, both profiles) that would carry it to production.
