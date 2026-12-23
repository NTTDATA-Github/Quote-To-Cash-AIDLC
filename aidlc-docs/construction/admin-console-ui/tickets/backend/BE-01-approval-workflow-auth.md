---
id: BE-01
title: Pending state + approve/reject for drafts and moves (roles/audit already exist)
category: Backend
severity: High
source: UX Audit §2
---

# Pending state + approve/reject for drafts and moves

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
  already is — decide which role(s) may approve, and whether the requester can approve
  their own request.
- Notification hook (at minimum, surfacing "waiting for your approval" to the right user)
  — scope TBD with product.

## Acceptance criteria
- [ ] An ERP type's draft can be approved or rejected by an authorized user, with the action recorded
- [ ] A subsidiary's pending connection move can be approved or rejected the same way
- [ ] A non-authorized user cannot approve, enforced server-side (not just hidden in the UI)
- [ ] FE-09's mocked UI is wired to these real endpoints once available
