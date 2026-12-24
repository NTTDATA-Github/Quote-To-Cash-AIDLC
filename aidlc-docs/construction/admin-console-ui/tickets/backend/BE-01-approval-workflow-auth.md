---
id: BE-01
title: Pending state + approve/reject for drafts and moves (roles/audit already exist)
category: Backend
severity: High
source: UX Audit §2
status: Closed (commit c73fd3f)
---

# Pending state + approve/reject for drafts and moves

## Closed

Generic `ApprovalRequest` primitive (`src/modules/reference/approvals/`), with
`erp_type_draft` and `subsidiary_move` wired in as its two kinds. Both require ADMIN and
refuse self-approval server-side. `pendingApprovals`/`pendingApprovalCount` queries added
(no email, per the decision above). `ApprovalActions` UI component built and mounted on
the ERP Type Overview page (fully functional); mounted but inert on the Subsidiary page
until BE-09 gives subsidiaries real backend ids. `approveConnectionOverride`'s matching
self-approval hole was flagged, not fixed here — tracked as
[BE-21](BE-21-connection-override-approval-hole.md).

**Related**: FE-09 (mocked approve/reject UI), FE-08 (new-ERP-type onboarding, same pattern)

## Problem
The app's "the assistant drafts, a human approves" safety model has no pending state or
approve/reject transition behind it today. An ERP type's draft and a subsidiary's pending
connection move both reach a "waiting for approval" state, but every path found is either
a read-only display field or a request-side mutation that applies immediately — nothing
stores the request as pending, and nothing exposes an approve/reject action. (The
role/audit *infrastructure* this would run on — `require_role`, `performed_by` — already
exists; see Scope.) The UI itself already assumes who approves: `conflicts/types.ts:12`
describes an `"approval"`-kind choice as one that "asks an Admin first" — take that as the
UI's working assumption (ADMIN approves) unless product says otherwise, rather than
treating "who can approve" as fully open.

## Why it matters
This is the safety mechanism every "the assistant proposes; you decide" message in the app currently promises but can't deliver. It's also the one place a real authorization model (who counts as an approver, can the requester approve their own request, is there an audit trail) actually matters — this can't be meaningfully mocked in the frontend alone.

## Decisions (2026-12-24)

- **A requester cannot approve their own request.** Standard separation-of-duties for an
  approval gate — allowing self-approval would defeat the safety mechanism this ticket
  exists to build. Enforce server-side (`requested_by != decided_by` at minimum), not just
  hidden in the UI.
- **Notification hook: a queryable "pending my approval" surface, not email.** No internal
  (operator-facing) notification infra exists anywhere in this codebase today — building
  email for this would be new infra for a need a simple query/badge already covers (the
  nav already has a conflicts badge pattern — FE-10). Scope this as a GraphQL
  field/count the UI can poll or badge against, matching that existing pattern. Revisit
  only if product specifically asks for push/email notification later.

## Scope
Narrower than it first looks: the three-role model (ADMIN / INTEGRATION / ORDER_OPS),
per-mutation role enforcement (`ctx.require_role(...)`, used throughout
`src/api/graphql/operator/schema.py`), and a `performed_by` audit field
(e.g. `resolve_conflict`, `resend_dead_letters`) **already exist** — this is not a
from-scratch auth build. What's actually missing is the pending state and the
approve/reject action itself:
- A `status` (`PENDING | APPROVED | REJECTED`) and `requested_by`/`decided_by`/timestamps
  on each approvable item (ERP type draft, subsidiary connection move from BE-09, and the
  new-ERP-type onboarding draft from FE-08) — today these either apply immediately
  (`setErpRoute`) or have no transition at all.
- Approve/reject mutations, gated by `require_role` the same way every other mutation
  already is — ADMIN approves (per the UI's own working assumption above); requester
  cannot approve their own request (decided above).
- A "pending my approval" query/count the UI can badge against (decided above — no email).

## Acceptance criteria
- [ ] An ERP type's draft can be approved or rejected by an authorized user, with the action recorded
- [ ] A subsidiary's pending connection move can be approved or rejected the same way
- [ ] A non-authorized user cannot approve, enforced server-side (not just hidden in the UI)
- [ ] FE-09's mocked UI is wired to these real endpoints once available
