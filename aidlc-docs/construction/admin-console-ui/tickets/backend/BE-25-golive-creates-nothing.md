---
id: BE-25
title: Connect wizard's "Go live" creates nothing real — no backend mutation exists
category: backend
severity: Critical
source: advisor() review during the production-readiness pass (2026-12-25) — read-only audit of what's real vs. fixture across ui/src/data/*/api.ts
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
