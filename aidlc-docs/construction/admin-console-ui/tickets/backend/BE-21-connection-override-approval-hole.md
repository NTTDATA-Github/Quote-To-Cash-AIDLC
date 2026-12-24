---
id: BE-21
title: "approveConnectionOverride has the same self-approval/no-reject hole BE-01 just fixed elsewhere"
category: backend
severity: Low
source: flagged by the BE-01 session (2026-12-24) — not one of BE-01's two named kinds, so left out of that ticket's scope
---

## Problem

BE-01 built a generic `ApprovalRequest` primitive and used it to replace
`approveTypeDocumentVersion` (which was INTEGRATION-gated, self-approvable, and had no
reject path) for ERP-type drafts, plus a new `requestSubsidiaryMove` flow for subsidiary
moves. `approveConnectionOverride` (near where the old `approveTypeDocumentVersion` used
to live in `schema.py`) has the exact same shape of problem and was not touched — it
wasn't one of BE-01's two named kinds.

It is now the only approval-shaped mutation in the codebase that doesn't go through the
new primitive.

## Recommended fix

Add `connection_override` (or similarly named) as a third kind on the existing
`ApprovalRequest`/`ApprovalService` from BE-01 (`src/modules/reference/approvals/`) —
this should be a small, mostly-mechanical change given the primitive and its
kind->applier wiring already exist; no new backend module needed.

## Acceptance criteria

- [ ] `approveConnectionOverride` goes through the same `ApprovalRequest` primitive as
      the other two kinds: PENDING state, self-approval refused server-side, reject path
      exists.

## Related

- [BE-01](BE-01-approval-workflow-auth.md) — the primitive this extends.
