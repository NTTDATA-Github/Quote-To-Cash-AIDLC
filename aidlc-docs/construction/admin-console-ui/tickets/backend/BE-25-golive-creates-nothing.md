---
id: BE-25
title: Connect wizard's "Go live" creates nothing real — no backend mutation exists
category: backend
severity: Critical
source: advisor() review during the production-readiness pass (2026-12-25) — read-only audit of what's real vs. fixture across ui/src/data/*/api.ts
status: Closed (commit 074cb67)
---

# "Go live" creates nothing real

**Related**: [BE-18](BE-18-dry-run-request-tester.md) made the wizard's dry run real; this
is the very next step in the same flow, and the one that was never actually built.

## Problem

`ui/src/data/connections/api.ts`'s `goLive` (line 479):

```ts
goLive: async (draftId) => {
  const draft = findDraft(draftId);
  ...
  if ((await realDryRun(draft)).checks.some((c) => c.outcome === "failed")) {
    throw new RejectedError("Fix the failed checks before going live.");
  }
  const detail = connectionFromDraft(draft);
  store.connections.push(detail);       // <- an in-memory JS array
  store.drafts.delete(draftId);
  return respond(detail);
},
```

The dry-run check it runs is real (BE-18). But the actual "go live" action — the thing the
button is named for — only pushes the new connection into a module-level JS array
(`store.connections`, a fixture). **No GraphQL mutation is called at all.** The connection
exists only in that browser tab's memory until the page reloads, at which point it's gone.
Nothing is persisted in Postgres, no `ErpInstance` row exists, nothing shows up in another
session or another operator's browser, and it cannot actually send or receive anything —
despite the wizard having just run a real dry run against it one screen earlier.

## Why it matters

This is the terminal step of the entire "connect a new ERP" flow — the one piece of work
every other Connect-wizard ticket (BE-18, FE-04, FE-17) builds up to. A demo that walks
the wizard end to end and clicks "Go live" will appear to succeed (the button does
something, a detail page even renders) and then silently not exist. This is the single
largest gap between "the wizard looks complete" and "the wizard is complete."

## Recommended fix

- A real `createConnectionFromDraft(erpType, name, address, environment, credentials)`
  (or equivalent) GraphQL mutation, persisting a real `ErpInstance` via
  `PostgresErpInstanceRepository` (or the memory profile's equivalent repo for local dev),
  reusing the same validation `realDryRun` already runs.
- `goLive` in `connections/api.ts` calls this mutation instead of pushing to `store.connections`.
- Decide what happens to credentials collected earlier in the wizard (a secret?) — reuse
  whatever secret-storage path connection credentials already go through elsewhere
  (`ErpInstanceService`/`SecretStore`), don't invent a second one.
- After this lands, the connection should appear in `ui/src/data/connections/api.ts`'s
  real list (once that's also wired — check whether `/setup/connections`'s list itself is
  still fixture-backed; if so, that's this ticket's natural companion, not separate scope).

## Acceptance criteria

- [ ] Walking the Connect wizard to "Go live" for a real ERP type creates a real,
      persisted `ErpInstance` — confirmed by reloading the page (or opening a second
      session) and still seeing the new connection.
- [ ] The new connection can immediately be used in the Request Tester and in real
      order delivery, with no further manual step.
- [ ] A failed dry-run check still blocks "Go live", unchanged from today.

## Resolution (2026-12-24)

Added `createConnectionFromDraft(draftId)` (`src/api/graphql/operator/schema.py`) rather
than the literal `createConnectionFromDraft(erpType, name, address, environment,
credentials)` the ticket sketched — BE-05 landed first in the same pass, so the draft
itself (not the client) is now the source of truth for those fields. It:

1. Loads the draft (BE-05); `Exception` with a clear message if it's gone.
2. Requires `name`/`address`/`environment` to be set (same message `goLive` already gave).
3. Re-checks adapter availability the same way `dryRunConnectionDraft` (BE-18) does —
   `'sap-s4' isn't supported yet.` for a type with no registered adapter, server-side,
   not trusted from an earlier client-side dry run.
4. Requires a tested secret (`resolve_secret`) — "Go live sends real orders from now on"
   is enforced, not just said.
5. Calls `ErpInstanceService.register(...)` — **the same register/secret-store path every
   other connection goes through**, not a second one invented for the wizard, per the
   ticket's own instruction. `auth_type` comes from `ERP_CATALOG` (`"BASIC"` for Odoo,
   `"NONE"` for NetSuite, matching its real OAuth1/native-probe design), not a UI picker —
   the wizard only ever collects a password.
6. Deletes the draft — "go live" is terminal.

`ui/src/data/connections/api.ts`'s `goLive` now calls this mutation and maps the real,
persisted `ErpInstance` it returns straight to `ConnectionDetail` (`realInstanceToDetail`).
`store.connections.push(detail)` is gone.

**Companion scope** (the ticket's own "if so, that's this ticket's natural companion, not
separate scope"): `/setup/connections`' list and detail were indeed still fixture-only.
`connections()`/`connection(id)` now check the fixture demo set first (so the 6 existing
fixture connections and `OwnChanges.test.tsx` are untouched), then fall back to the real
`erpInstances` query for any ID not in that set — which is exactly every connection "Go
live" creates. The fallback swallows a network/GraphQL failure (returns nothing extra)
rather than breaking the whole list, since most of this app still runs on fixtures alone
with no backend reachable at all, and the handful of real connections this adds are never
the only way to see this list.

**Confirmed, not assumed**, that the new connection needs no further wiring to be usable:
the Request Tester and order delivery resolvers already read the same
`ctx.container.erp_instances` repository `ErpInstanceService.register` writes into
(`grep -n "erp_instances.get(" src/api/graphql/operator/schema.py` — same calls used by
`dryRunConnectionDraft`'s sibling, the Request Tester's `listOperations`/`previewRequest`/
`runRequestLive`, and order delivery).

**Deliberately out of scope**, called out rather than silently skipped:
- Per-ERP-type credential fields beyond the sign-in app ID/secret (e.g. Odoo's
  `database`) — a pre-existing gap equally true for every connection already, not
  something this ticket's acceptance criteria ask to fix.
- Wiring the draft's `subsidiaries` into real subsidiary routing (`setErpRoute`) at
  go-live time — the real backend's routing model is subsidiary-initiated
  (`subsidiary_routes_connection_uq`), not connection-initiated, an architecture mismatch
  none of this pass's five tickets ask to resolve.
- `requestLimit`/`polling` on a real connection — no backend model exists for either
  (confirmed by search); a freshly go-live'd connection gets the same defaults a brand
  new connection always started with. Pausing, replacing the sign-in secret, or editing
  own-changes on a *real* connection through this admin console is equally unwired — only
  creating one and seeing it (list, detail, Request Tester, order delivery) was asked for.

Added `tests/integration/test_be25_golive_graphql.py` (go-live is refused without a
tested secret; go-live persists a real `ErpInstance`, deletes the draft, and the instance
is still there on a brand-new query against the same container — the literal "reload"
acceptance criterion) and frontend coverage in `ui/src/data/connections/api.test.ts`.

`pytest src tests -q`: 804 passed, 4 skipped (791 + 13 new, 0 regressions).
`npm run check`: clean.
