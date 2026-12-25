---
id: FE-21
title: Connect-an-ERP wizard has no assistant entry point, even at its highest-friction steps
category: Frontend
severity: Medium
source: production-readiness pass (2026-12-25) — created per the user's request to reduce
  onboarding mental load; the three existing assistant boxes (standardized by FE-14/PL-04)
  all sit on ERP-type setup pages, none inside the per-connection wizard
---

# Connect-an-ERP wizard has no assistant entry point

**Page/component**: `ui/src/features/setup/connections/wizard/` — specifically
`StepSignIn.tsx` and the Field Mapping step reached from the wizard

## Problem

The app has three real, LLM-backed assistant entry points (ERP type Overview's "Change
the setup", the connection-level "Propose change", Field Mapping's "Ask about this
mapping" — all now visually standardized per FE-14/PL-04), but every one of them lives on
an ERP-type-level setup page. The Connect-an-ERP wizard — the flow an operator actually
runs per connection, and the one most likely to be run under time pressure while onboarding
a client live — has zero assistant presence across its 6 steps. Sign-in (step 3) and field
mapping (step 5) are exactly the two steps people get stuck on (per FE-01/FE-04/FE-17's own
findings), and both currently offer nothing but raw form fields and error text.

## Why it matters

The user explicitly asked for AI assistance to be available wherever it reduces onboarding
mental load, not just on the pages that happen to already have it. A wizard is, by
definition, the moment a user is most likely to want to ask "what does this field mean" or
"why did sign-in fail" instead of hunting through documentation — exactly what the existing
assistant backends (BE-02/BE-13's real extraction) already answer elsewhere in the app.

## Recommended fix

- Add a small "Ask the assistant" entry point to the wizard's Sign-in step, using the same
  visual treatment FE-14/PL-04 standardized (accent Panel + SparkleIcon), that can answer
  plain-language questions about the current ERP type's sign-in requirements (reuse
  whichever backend service already powers the Overview/connection-level boxes — don't
  build a second one).
- Surface Field Mapping's existing "Ask about this mapping" panel (`MappingChatPanel`) from
  inside the wizard's own Field Mapping step, rather than requiring the user to leave the
  wizard and find the ERP type's own Field Mapping page.
- Keep both as a genuinely optional, dismissible aid — the wizard's existing validation and
  step-gating must keep working exactly as before; this is additive, not a replacement for
  the form fields themselves.

## Acceptance criteria

- [ ] The wizard's Sign-in step has a working, real (not mocked) assistant entry point
      answering questions about that ERP type's sign-in requirements
- [ ] The wizard's Field Mapping step surfaces the same real mapping-chat assistant already
      used on the ERP type's own Field Mapping page, without leaving the wizard
- [ ] Both reuse the existing FE-14/PL-04 visual pattern and an existing backend service —
      no new assistant backend, no mocked chat
- [ ] The wizard's existing step validation/gating is unaffected
