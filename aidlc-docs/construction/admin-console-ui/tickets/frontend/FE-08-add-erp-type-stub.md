---
id: FE-08
title: Build the already-designed "add ERP type with the assistant" flow
category: Frontend
severity: Medium
source: UX Audit §10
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
