---
id: BE-27
title: Error handling / retry policy is stored but never read by real delivery
category: backend
severity: Medium
source: BE-08's and BE-17's own closed sections, both flagging this but neither given its own ticket — surfaced again during the production-readiness pass (2026-12-25)
---

# Error settings and retry policy change nothing yet

**Related**: [BE-08](BE-08-field-mapping-configuration-model.md) persists
`ErrorSettings`/`RetryPolicy` behind the Error Handling tab; [BE-17](BE-17-mapping-document-not-wired-to-delivery.md)
wired Field Mapping and Status Rules to live delivery but explicitly left this out of
scope.

## Problem

An operator can open the Error Handling tab, edit retry/backoff policy and error-action
rules, and save/approve a version — the document persists correctly (BE-08 built real
storage and validation for it). But **nothing in the real delivery or reconcile path ever
reads it.** `TypeDocumentService.get_error_settings` has no live-delivery-side caller
anywhere in the codebase (confirmed: BE-17's own session searched for one and found
none). Whatever retry/backoff behavior real delivery has today comes from wherever it was
hardcoded before this document model existed, completely independent of what this screen
shows and lets you edit.

## Why it matters

This is the kind of gap a demo walkthrough won't catch (the screen looks complete, saving
appears to work, there's no error) but that breaks the moment someone actually relies on
it: an operator who changes a retry policy here, believing it now governs retries, is
wrong, with no indication anywhere that their change was inert.

## Recommended fix

- Identify where retry/backoff and error-classification actually happen today in the real
  delivery/webhook-dispatch path (`src/modules/integration/webhooks_outbound/` and
  wherever outbound submission retry logic lives) and thread
  `TypeDocumentService.get_error_settings`'s result through it, the same way BE-17 did for
  Field Mapping (`DocumentBackedProfileRepository`) and Status Rules (`status_resolver`).
- If current delivery retry logic is structured in a way that can't cleanly take this
  input yet, say so plainly rather than bolting it on awkwardly — this may be more than a
  one-session change depending on what's there.

## Acceptance criteria

- [ ] A saved, approved Error Handling document's retry policy measurably changes real
      delivery's retry/backoff behavior (not just storage).
- [ ] A saved, approved error-action rule measurably changes what real delivery does on
      the error it targets.
- [ ] With no approved Error Handling document for an `erp_type`, delivery's existing
      hardcoded behavior is unchanged (same "static profile unless overridden" principle
      BE-17 already established for the other two tabs).
