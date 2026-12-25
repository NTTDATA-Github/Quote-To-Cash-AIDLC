---
id: BE-21
title: "approveConnectionOverride has the same self-approval/no-reject hole BE-01 just fixed elsewhere"
category: backend
severity: Low
source: flagged by the BE-01 session (2026-12-24) — not one of BE-01's two named kinds, so left out of that ticket's scope
status: Closed (commit 9a7fb4a)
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

## Resolution (2026-12-24)

Built on BE-26's draft/live/retired split for instance overrides (done first, in the same
session, since the new real "approve" step is exactly where this belongs): added
`connection_override` as a third kind on BE-01's `ApprovalRequest`/`ApprovalService`,
mechanically — no new backend module, exactly as scoped.

- **`composition.py`**: `_approval_appliers` gained `apply_connection_override`, calling
  `type_document_service.approve_instance_override(subject_id, int(payload["version"]),
  decided_by)` — the same shape as `apply_erp_type_draft`'s
  `approve_version(subject_id, version, decided_by)`, registered under
  `"connection_override"` alongside the existing three kinds.
- **`schema.py`**: removed the old direct `approveConnectionOverride` mutation entirely
  (it had no callers in `ui/src` — confirmed by search — so there was nothing to migrate
  on the frontend side). `saveConnectionOverrideDraft` and `applyConnectionFieldOverride`
  — the two mutations that write a new override draft version — now each open a PENDING
  `connection_override` request for the version they just wrote, via a new
  `_open_override_draft_approval` helper that mirrors `_open_draft_approval`
  (`erp_type_draft`'s own equivalent). Approving or rejecting now goes exclusively through
  the existing generic `approveRequest`/`rejectRequest` mutations, same as the other three
  kinds.
- **No change needed** in `src/modules/reference/approvals/` itself — `ApprovalService`
  already enforces PENDING state, server-side self-approval refusal
  (`requested_by != decided_by`) and the reject path for every kind generically; adding a
  fourth kind required zero changes there, confirming the ticket's own estimate that this
  would be "small, mostly-mechanical."

Covered end-to-end by a new `tests/integration/test_connection_override_approval_graphql.py`
(mirrors `test_mapping_chat_graphql.py`'s GraphQL-schema-execution style): saving a draft
opens a PENDING `connection_override` request; the requester cannot approve their own
request (server-side, through the real GraphQL mutation, not just a hidden button); a
non-ADMIN is refused; a different ADMIN approving both marks the request APPROVED *and*
actually promotes the override to `live` (asserted via
`type_document_service.get_instance_override`, not just the approval record); rejecting
leaves the override a `draft`. All three acceptance-criteria bullets (PENDING state,
self-approval refused server-side, reject path exists) are exercised directly.
