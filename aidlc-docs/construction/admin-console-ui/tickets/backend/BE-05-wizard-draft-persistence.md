---
id: BE-05
title: Persist wizard drafts and in-progress setup state server-side
category: Backend
severity: Medium
source: UX Audit, fixture note
status: Closed (commit 074cb67)
---

# Persist wizard drafts and in-progress setup state server-side

**Page/component**: Connect-an-ERP wizard draft state — `ui/src/data/connections/api.ts` (`store.drafts: Map<Id, ConnectionDraft>`), and similarly any other in-progress multi-step form

## Problem
Every wizard draft (and other in-progress state, e.g. a newly-added subsidiary) currently lives only in the frontend's in-memory mock store. A full page reload discards it entirely — confirmed live: navigating directly to a saved step mid-wizard after a reload showed "This setup was not found," despite the wizard's own header promising "Progress is saved as you go."

## Why it matters
This is expected and consistent with the project's documented fixture-first build order, not a one-off bug — but it needs real server-side persistence before the product ships, or the "saved as you go" promise is false exactly when a user's session is interrupted (browser restart, crash, reopening a bookmarked link).

## Recommended fix
Persist wizard drafts (and other in-progress multi-step state) server-side, keyed by draft ID, surviving a reload and a new session. Audit for any other "saved as you go"-style copy elsewhere in the app that makes the same promise today without backing it.

## Acceptance criteria
- [ ] A wizard draft survives a full page reload and can be resumed from its saved step
- [ ] Any other screen with similar "progress is saved" copy is checked and either backed by real persistence or has its copy corrected

## Resolution (2026-12-24)

Added a new `connection_drafts` backend module
(`src/modules/reference/connection_drafts/{domain,application,infrastructure}`), following
the same repository/service/composition pattern as every other reference module:
`ConnectionDraft` (dataclass: `draft_id, type_id, reached_step, name, address, environment,
sign_in, subsidiaries, mapping, secret_ref, secret_info`), `ConnectionDraftService`
(`create`/`get`/`save`/`delete`/`test_sign_in`/`resolve_secret`), `InMemoryConnectionDraftRepository`
and `PostgresConnectionDraftRepository` (new table `connection_drafts`, migration
`0035_connection_drafts.py`), wired into `Container`/`_build_memory_container`/
`_build_postgres_container` in `src/composition.py`.

Exposed over GraphQL (`src/api/graphql/operator/{types,schema}.py`): a `connectionDraft(draftId)`
query (returns `null` for a missing draft, same pattern as `subsidiary`), and four mutations —
`createConnectionDraft`, `saveConnectionDraft`, `deleteConnectionDraft`,
`testConnectionDraftSignIn`. A tested secret goes through the exact same `SecretStore` path
every other credential in this codebase uses (SECURITY-12) — only `SecretInfo` (saved-at,
saved-by, last 4 characters) round-trips to the client, never the raw value.

Rewrote `ui/src/data/connections/api.ts` to call these instead of the old
`store.drafts: Map<Id, ConnectionDraft>` — `connectionDraft`/`createDraft`/`saveDraft`/
`deleteDraft`/`testDraftSignIn` all now hit the real backend unconditionally (same
reasoning this file already gives for `proposeConnectionChange`/`addProposedChange`: a
draft has to actually survive a reload or a second browser to be worth calling a draft).
The wizard's header copy, "Progress is saved as you go," is unchanged — it is now true.

**Audit for the same promise elsewhere** (`grep -rniE "saved as you go|progress is saved|
autosave|saves automatically"` across `ui/src`): no other occurrence found. The "Add
subsidiary" flow (the ticket's other named example of "in-progress state") is a
single-step dialog with no multi-step draft and no "your progress is saved" claim — an
unsaved form like any other, not the same promise, so nothing to fix there.

Added backend coverage: `src/modules/reference/connection_drafts/tests/test_service.py`
(9 tests: create/get/save/clamping `reached_step`/subsidiaries cleared on type change/
test-sign-in secret handling/short-secret rejection/delete) and, together with BE-25,
`tests/integration/test_be25_golive_graphql.py` (draft survives a second, independent
GraphQL read — the point of this ticket — plus the `null`-for-missing-draft query path).
Frontend coverage in `ui/src/data/connections/api.test.ts`.

`pytest src tests -q`: 804 passed, 4 skipped (791 + 13 new, 0 regressions).
`npm run check`: clean.
