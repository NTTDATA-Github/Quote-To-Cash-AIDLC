---
id: FE-08
title: Build the already-designed "add ERP type with the assistant" flow
category: Frontend
severity: Medium
source: UX Audit §10
status: Closed (commit d2cac55)
---

# Build the already-designed "add ERP type with the assistant" flow

**Page/component**: `/setup/erp-types/new`, reachable from Setup → ERP types' "Add ERP type with the assistant" button, the Microsoft Dynamics 365 row's "Review" action, and the wizard's "Not in the list?" link (FE-04)

## Problem
All three entry points land on the same unbuilt stub ("This screen is designed but not built yet"), despite a full design for this exact screen already existing (`design/admin-console/screens/erp-type-assistant-draft.html`), including a working "Approve and use it" review flow.

## Why it matters
Unlike a single idle nav link, this is reached from a primary call-to-action button, a specific row's own action, and the wizard's fallback path — three reasonable attempts to onboard a new ERP type all land on the same wall.

## Recommended fix
Build the already-designed flow (checks list, "Drafted by the assistant" state, "Approve and use it"), as a mocked flow consistent with the rest of the app's fixture-first pattern. Note: the approve action itself should follow the shared approve/reject pattern from FE-09 / BE-01, not a one-off button.

## Acceptance criteria
- [ ] All three entry points land on a working onboarding flow, not a stub
- [ ] The flow matches the existing design screen's structure (checks, drafted-by-assistant state, approve action)

## Resolution (2026-12-25)

Built `/setup/erp-types/new` (`ui/src/features/setup/erp-types/draft/ErpTypeDraftPage.tsx`), replacing the
`NotBuilt` stub. All three entry points (`ErpTypesPage`'s "Add ERP type with the assistant" button, the
Dynamics 365 row's "Review" action, and `StepChooseErp`'s "Not in the list?" link) already pointed at this
route — they needed no changes, only a real page behind it.

**What was built:**
- `ui/src/data/types.ts`: `AssistantDraftItem`/`AssistantDraftDocument`/`AssistantDraft` types.
- `ui/src/data/fixtures/erpTypes.ts`: `erpTypeAssistantDraft` fixture, matching the design script's own
  Dynamics 365 sample 1:1 (sign-in/send/dedup/updates/status/errors, 3 of 6 needing a check — consistent with
  the ERP types list's existing "Assistant draft, 3 to check" fixture row), plus a `source` string per item
  for "See where this came from" and the sidebar's documents/credential-fields lists.
- `ui/src/data/api.ts` / `queries.ts`: `erpTypeAssistantDraft`, following the same fixture-first query pattern
  as every other ERP type screen.
- `ErpTypeDraftPage.tsx` (+ `.module.css`): the progress stepper (step 3, "You check it"), the "Drafted by the
  assistant" framing via the FE-14/PL-04 accent-`Panel` + `SparkleIcon` pattern (as the ticket asked), one card
  per item with its badge ("Sure"/"Please check"/"Checked"/"Changed") and, while pending, the question callout
  and three actions — "Looks right" resolves the check; "Change it" reveals an `AssistantPrompt` to record a
  free-text note (local state only, matching the fixture-mocked nature of the content) and resolves the check
  too; "See where this came from" reveals the item's `source` line. The sidebar mirrors the design's "What the
  assistant read" (documents + "No test system connected") and "Each connection will need" panels, plus the
  privacy note. "Discard draft" opens a confirm dialog and navigates back to the ERP types list. "Try a test
  order" is rendered disabled (no test system/connection exists yet for a type that was never live) rather
  than faked.
- `ErpTypeDraftPage.test.tsx`: covers all three entry points landing on the real flow (not the stub), items
  rendering with their check/no-check badges, resolving a check and the progress count updating, revealing a
  source, and the approve action going through the shared pattern.

**Judgment call — the approve action's backend wiring:** the ticket's own note (FE-09/BE-01's shared
approve/reject pattern, not a one-off button) is implemented literally: the page mounts the real
`ApprovalActions` component with `kind="erp_type_draft"` `subjectId={draft.typeId}` — the exact same component,
same props shape, as the ERP type Overview draft and the subsidiary-move approval use, making real GraphQL
calls against the real `operator` approvals API. No bespoke approve button was written.

Investigated whether `erp_type_draft`'s existing applier (`apply_erp_type_draft` in `src/composition.py`,
backed by `TypeDocumentService.approve_version`) fits "create a brand-new ERP type from scratch": it does not
cleanly. `approve_version` just marks an already-`save_draft`'d version live; `save_draft` itself doesn't
actually require the `erp_type` to pre-exist (an unknown type's `max_version` is 0, so a first save becomes
v1), so the primitive *could* in principle support this. But making that real would mean inventing a complete,
schema-valid `TypeDocumentContent` (fields/status rules/error rules) for Microsoft Dynamics 365 from the
narrative draft items shown here, plus a new "start a draft for a type that doesn't exist yet" GraphQL
mutation to call `save_draft` and open the approval — a materially different and much larger piece of work
than this Medium frontend ticket, and not something a backend kind/applier change alone would solve.

Per the ticket's explicit fallback ("if real backend wiring for 'create a new ERP type' doesn't exist at all,
it's fine to keep the draft/review/document-reading parts as fixture-mocked... as long as the approve action's
UI genuinely reuses the shared ApprovalActions pattern"), that's the path taken: the draft content stays
fixture-mocked, and `ApprovalActions` is wired for real. In today's backend there is no seeded pending
`erp_type_draft` request for subject `dynamics-365`, so by design `ApprovalActions` shows nothing there (the
same honest "no PENDING request for this subject" behavior it already has on the ERP type Overview page for
`sap-s4`/`netsuite`/`odoo` and on the subsidiary detail page) until a real draft/request exists for it —
verified in tests by mocking `PendingApprovals` to return one, which makes the real "Approve" control appear
and work exactly as it does elsewhere.

**Left out of scope, and why:** a real "create a new ERP type from scratch" backend mutation/kind (see above —
a distinct, larger piece of work); giving "Try a test order" real behavior (no connection/test system exists
for a type that was never live — `RequestTesterPage` itself requires an existing `erpTypeDetails`/tester-setup
fixture entry, which `dynamics-365` intentionally has none of until it's approved); persisting "Change it"
notes anywhere beyond the page's own local state (there is nothing real yet to send them to).

**Tests:** `cd ui && npm run check` (tsc --noEmit, eslint --max-warnings 0, stylelint, prettier --check, vitest
run) exits 0 — 155 tests pass across 30 files, including the 8 new ones in `ErpTypeDraftPage.test.tsx`. No
Python files were touched, so the backend CI gates were not run.
