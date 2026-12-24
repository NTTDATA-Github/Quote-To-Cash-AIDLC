---
id: BE-18
title: Dry run + Request Tester — real new backend surface (BE-12 slice 2)
category: backend
severity: Medium
source: BE-12's own scope, split out after Slice 1 closed (2026-12-24) — real new work, nothing to reuse but POC code
status: Closed (commit f5ba96c)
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

## Closed

Commit `f5ba96c`. `preview.py` (new) ports the POC's dry-run/origin-tracking logic onto
the real `Profile`/`Step`/`Scope` model — zero `poc/` imports — wired into real resolvers
(`dryRunConnectionDraft`, `testerSetup`, `prepareTesterRequest`, `runTesterRequest`) and
the UI (`connections/api.ts`'s dry-run gate, `tester/api.ts` fully off fixtures).
`WRITE_OPERATIONS = {submit, cancel}` is the one source of truth for the sandbox-only
live-write gate; `timeout_seconds` is enforced at the real per-request call site for both
`submit` and the Tester's own generic-read path.

Fifteen real defects were found and fixed across four `advisor()` review rounds before
this was reported done, each with a regression test and a live re-check — among them: a
missing field inside a `template` rule replaced the whole value instead of just itself; a
failed live run looked identical to a success; a blank cancel id could have gone out over
the wire; "no sign-in needed" was wrong for every Odoo call; a connection with no real
orders yet couldn't be tested at all. Full account in the session's own report.

Independently re-verified before committing: full test suite (791 backend, 96 UI) and
lint all passed; 5 of the highest-risk claims spot-checked directly against the code
(write-ops gate, cancel guard, the JSON-RPC envelope against the real sender, template
filter preservation, timeout enforcement at both call sites) all confirmed exactly as
reported; separately, 3 of the live-browser claims (missing-field placeholder naming, a
failed run showing no stale "understood" panel, a genuine 404 shown bare rather than as
"404 OK") were re-driven live again, independently, against the running app, with the
same result — 8 checks in total, not 8 "against the code" as an earlier version of this
note said; the 3 live ones were against the running app, not a code read.

**Surfaced, not caused**: the Connect wizard's SAP step 7 now honestly fails (`✗ 'sap-s4'
isn't supported yet.`), where the old fixture-only dry run always silently said "ready."
Confirmed pre-existing: `registry.py` (last touched by BE-17) deliberately never registers
SAP's real adapter, per ADR-0021/0022 — not a regression this ticket introduced.

**Shared-checkout note**: this session's own `ports.py` field (`ErpTarget.timeout_seconds`)
was committed separately, just ahead of this commit, after a concurrent commit on this
same branch (BE-24's fix) staged the whole of `composition.py` mid-session and picked up
one of this ticket's own not-yet-committed lines — without the matching `ports.py` field,
that line would have raised `TypeError` on the first ERP connection resolved. Caught and
fixed before anything else landed; see commit `db35a10`.

**Left for later, flagged not silently skipped**: `saveTestExample` has no backend
persistence and rejects clearly rather than faking a save; `goLive` (creating a real
connection from a draft) stays fixture — no backend mutation exists yet; `scripts/local.sh`
doesn't pass the `--http h11` flag this environment's `uvicorn` needs (worked around this
session, not fixed in the script).
