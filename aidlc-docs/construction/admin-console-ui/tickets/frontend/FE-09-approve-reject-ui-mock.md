---
id: FE-09
title: Build a shared approve/reject UI (mocked) for pending drafts and moves
category: Frontend
severity: High
source: UX Audit §2
status: Closed (commit 0d3a657) — built real, not mocked; found already done while auditing the backlog (2026-12-25)
---

# Build a shared approve/reject UI (mocked) for pending drafts and moves

**Page/component**: ERP type Overview ("Draft v2 waiting for approval"), Subsidiary detail's "Change where orders go"

## Problem
Two independent surfaces produce a "waiting for approval" state — an ERP type's draft, and a subsidiary's pending connection move — and neither has any UI for someone to actually approve or reject it. A design for a review-and-approve flow exists (`design/admin-console/screens/erp-type-assistant-draft.html`) but was built for the separate new-ERP-type onboarding stub (FE-08), not for either of these two cases.

## Why it matters
"Someone approves it" is the safety mechanism the assistant-drafts-changes model and the subsidiary-move flow both depend on. Right now both can sit "waiting for approval" indefinitely with no path for anyone to act.

## Recommended fix
Design and build one shared approve/reject UI pattern, used by both surfaces, following the existing design screen's review pattern (checks, "Approve and use it") adapted for these two cases. Build this against the existing mock store first (matching the rest of the app); real authorization (who is allowed to approve) is tracked separately in BE-01 and should land before this goes to production.

## Acceptance criteria
- [ ] An ERP type's draft can be approved or rejected from the Overview page
- [ ] A subsidiary's pending connection move can be approved or rejected from its detail page
- [ ] Both use one shared component/pattern, not two bespoke ones
- [ ] Clearly flagged as needing real authorization (BE-01) before this ships to production use

## Resolution (2026-12-25)

Already built, by the BE-01 session (commit `0d3a657`), ahead of this audit — not caught at
the time because the BE-01 session closed BE-01 itself but never circled back to mark this
UX-audit ticket closed. One shared `ApprovalActions` component (`ui/src/features/approvals/`)
mounted on both surfaces exactly as scoped — `ErpTypeOverviewPage.tsx` (`kind="erp_type_draft"`)
and `SubsidiaryDetailView.tsx` (`kind="subsidiary_move"`) — wired to the real
`pendingApprovals`/`approveRequest`/`rejectRequest` GraphQL surface, not the mock store the
ticket itself called for: by the time this got built, BE-01's real authorization had already
landed, so there was no reason to build a mock only to replace it immediately after. Both
kinds have real backend appliers (`src/composition.py`'s `_approval_appliers`) — approving an
ERP type draft actually calls `TypeDocumentService.approve_version`, approving a subsidiary
move actually calls `QuoteService.set_erp_route`. Confirmed via `ApprovalActions.test.tsx`
(4/4 passing) and by reading both appliers directly.
