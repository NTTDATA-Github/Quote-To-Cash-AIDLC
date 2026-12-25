---
id: BE-28
title: Error Handling's retry/backoff schedule is stored but delivery retry timing isn't app-level
category: backend
severity: Medium
source: BE-27's own resolution — explicitly flagged as separate, structural work, never actually filed as its own ticket until now (2026-12-25 README reconciliation)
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

- [ ] A decision is recorded on the mechanism (app-level scheduler vs. a redelivery
      primitive the queue itself supports) before building either.
- [ ] A saved, approved Error Handling document's retry/backoff schedule measurably
      changes real delivery's retry timing (attempt count and delay), not just storage.
- [ ] With no approved schedule for an `erp_type`, delivery's current fixed-queue-redrive
      behavior is unchanged.
