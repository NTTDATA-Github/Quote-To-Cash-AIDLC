---
id: BE-20
title: requestLimit/polling operational config for a connection
category: backend
severity: Low
source: BE-12's own scope — deliberately excluded from its acceptance criteria; flagged by the BE-12 session as a separate ticket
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
