---
id: BE-18
title: Dry run + Request Tester — real new backend surface (BE-12 slice 2)
category: backend
severity: Medium
source: BE-12's own scope, split out after Slice 1 closed (2026-12-24) — real new work, nothing to reuse but POC code
---

## Area

Connect wizard's dry run (`DryRunResult`) and the Request Tester
(`ui/src/data/tester/types.ts`) — both still 100% fixture-backed. Confirmed by the BE-12
session: this needs a `DryRunResultType`, tester mutations, and extracting `prepare_step`
from the config engine's executor plus porting `poc/backend/app/engine/live.py`'s
per-field origin-tracking (`base_url`, `settings.<key>`, `order.<field>`, `lookup:<list>`)
— there is no existing production code to wire this onto, unlike BE-12's Slice 1.

## Why it matters

Both are core to trusting a connection before it goes live — dry run previews what the
ERP will actually receive; the Request Tester shows where each value in a request came
from. Neither works today; an operator setting up a connection can't verify it will behave
correctly before going live.

## Recommended fix

- Port (not just reference) `poc/backend/app/engine/preview.py`'s "raises on a real
  problem" dry-run logic and `live.py`'s origin-tagging into the real `config_engine`
  module — `poc/` is slated for deletion (BE-15), so this can't stay a live dependency on
  it.
- Check what BE-17's `DocumentBackedProfileRepository` and the executor already resolve
  before assuming the POC's shape maps 1:1 — some of `live.py`'s "where did this value come
  from" tracking may already be partially covered by the real engine's rule resolution.
- Build the GraphQL surface: a dry-run mutation/query returning `DryRunResultType`, and
  tester mutations that build and show an origin-tagged request for any operation against
  any connection, in preview or live mode.
- **Wire the UI to it as part of this ticket** (same pattern BE-13/BE-02 followed for their
  own features) — `ui/src/data/connections/api.ts`'s dry-run call and
  `ui/src/data/tester/` are both still fixture-only; don't leave them disconnected once the
  real backend exists.
- `timeout_seconds` (stored since BE-12 Slice 1, not enforced anywhere) is a small, related
  follow-up worth bundling here since it touches the same per-request call path.

## Acceptance criteria

- [ ] Dry run reuses ported preview logic (not a live `poc/` dependency) and is wired to
      the Connect wizard's real UI.
- [ ] The Request Tester can build and show an origin-tagged request for any operation
      against any connection, in preview or live mode, wired to its real UI.
- [ ] `timeout_seconds` is enforced at the real per-request call site.

## Related

- [BE-12](BE-12-connection-health-and-detail.md) — Slice 1 (health/checks/secrets), closed;
  this is Slice 2.
- [BE-15](BE-15-finish-adapter-retirement.md) — `poc/` deletion; do this ticket first.
