---
id: BE-27
title: Error handling / retry policy is stored but never read by real delivery
category: backend
severity: Medium
source: BE-08's and BE-17's own closed sections, both flagging this but neither given its own ticket — surfaced again during the production-readiness pass (2026-12-25)
status: Closed, partial (commit 211e14e) — error-action rules wired to live delivery; retry/backoff schedule deliberately deferred, see Resolution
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

## Resolution (2026-12-24)

**Partial, by design — exactly the split the ticket itself flagged as plausible.**
Error-action-rule classification is wired into real delivery, the same way BE-17 wired
Field Mapping and Status Rules. The retry/backoff schedule (`RetryPolicySpec`) is not, and
is a genuinely separate, larger piece of work — explained below, not bolted on.

### What's wired: error-action rules → `DocumentBackedProfileRepository`

`TypeDocumentService.get_live_error_rules(erp_type)` (live-only, type-level — error rules
are not instance-overridable, per BE-08/BE-17's own note) feeds the same overlay BE-17
built for Field Mapping: `DocumentBackedProfileRepository.get()`
(`type_document/infrastructure/document_backed_profiles.py`) now also patches the static
`Profile.errors` (`ErrorRules`) that `config_engine.domain.errors.classify_status` reads
to decide `SubmissionResult.terminal` — the one place "does this ERP error retry or
reject the order" is actually decided today.

For each live `ErrorRuleSpec`:
- **`match.statuses`** (exact int HTTP codes): `action == "retry_backoff"` adds the
  status to `errors.transient`; any other action removes it, forcing that status
  terminal even if the static profile's own list would otherwise have retried it. A
  status only covered by the `"5XX"` wildcard can't be safely carved out of it (no way to
  guess every other 5xx code an ERP might return), so forcing-terminal only works when
  the status is listed individually — documented, not silently wrong.
- **`match.message_contains`**: becomes a `BodyRule` per known error-body shape
  (`config_engine.domain.errors.message_body_rules`, built from the same `_MESSAGE_PATHS`
  `classify_status` already uses to extract a human message), checked *before* the static
  profile's own `body_rules` so the operator's approved rule wins.
- **`"TIMEOUT"`** in `match.statuses` is accepted (BE-08 already validates/stores it) but
  inert — `classify_status` only ever classifies HTTP responses; a network-level timeout
  raises `ProfileHttpError(terminal=False)` unconditionally in `executor.py`, before
  `classify_status` is ever called, with no profile input at all.
- **`match.header_name`/`header_value`/`after_sending`/`otherwise`** are accepted and
  stored but not wired — `classify_status` has no call site for them today (headers
  aren't even passed to it). As it happens, **this doesn't leave any operator-authored
  rule silently inert**: `ErrorRuleForm.tsx` (the only way an operator creates a custom
  rule) exposes exactly `statuses`, `messageContains`, `action` (restricted to
  `stop_alert`/`needs_decision`/`retry_backoff` — `wording.ts`'s `EDITABLE_ACTIONS`) and
  `resellerMessage`. The header/after-sending/otherwise fields only exist for
  built-in/system rules (`refresh_token_retry_once`, `verify_then_decide`) that aren't
  operator-authorable through this UI at all, so every field an operator can actually set
  on a custom rule is now wired.
- With no live error rules for an `erp_type`, `get()` returns the static profile
  completely unchanged — same "static profile unless overridden" principle as the other
  two tabs.

Proven at three levels, same as BE-17: `type_document/tests/test_document_backed_profiles.py`
(the overlay in isolation — status add/remove, wildcard limitation, message-shape
matching, document-rule-wins-over-static-rule, no-rules-no-op),
`type_document/tests/test_live_delivery.py` (`get_live_error_rules`'s
live/draft/no-document behavior), and
`tests/integration/test_document_driven_delivery.py` (two new tests: a live
`retry_backoff` rule turning a *real*, wire-level NetSuite HTTP 400 rejection from the
mock server transient instead of terminal, by status code and separately by message text —
not just a unit test of the overlay).

### What's deliberately NOT wired: `RetryPolicySpec` (schedule/backoff timing)

This is the piece the ticket itself said might not fit in one session, and it doesn't,
for a structural reason, not a time-pressure one: **`order-delivery`'s retry timing isn't
decided by application code today.** `DeliveryHandler.handle()` (`erp/application/
delivery.py`) just calls `mark_retrying(attempt=1, next_retry_at="")` — hardcoded, no real
attempt count — and raises `DeliveryRetry` so the message queue redrives it. The actual
schedule (`maxReceiveCount = 5`, exponential backoff between attempts) is fixed
infrastructure config on the `order-delivery.fifo` queue itself
(`aidlc-docs/inception/application-design/messaging-topology.md`), not something any
Python code reads per erp_type or per order.

`RetryPolicySpec`'s `schedule_minutes`/`then_every_minutes`/`give_up_after_hours` describe
a far richer, per-erp_type schedule than "5 attempts, queue-fixed backoff." Making it real
needs the delivery path to stop delegating retry timing to the queue's redrive policy and
instead track a real attempt count and compute its own `next_retry_at` — a different
retry mechanism (an app-level scheduler or delayed-redelivery primitive), not a parameter
this queue-redrive design can take. That's a real piece of infrastructure/architecture
work in its own right, not a follow-on to this ticket's wiring job — filing it as a
separate ticket rather than attempting a partial, misleading version of it here (e.g.
reading the schedule but not actually scheduling anything by it).

**Net**: acceptance criterion 2 (error-action rules) is met and proven end-to-end.
Criterion 1 (retry policy) is not — the Error Handling tab's retry-policy fields remain
stored/validated/approvable (BE-08) but inert, same as before this ticket, with the
"why" now in code (`document_backed_profiles.py`'s module docstring) and here, not just
absent. Criterion 3 (no document → unchanged behavior) holds for the part that's wired.
