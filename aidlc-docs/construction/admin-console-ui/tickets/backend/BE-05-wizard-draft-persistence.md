---
id: BE-05
title: Persist wizard drafts and in-progress setup state server-side
category: Backend
severity: Medium
source: UX Audit, fixture note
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
