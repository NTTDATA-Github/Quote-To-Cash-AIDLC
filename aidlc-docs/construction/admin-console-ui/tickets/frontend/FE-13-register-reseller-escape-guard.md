---
id: FE-13
title: Register reseller — Escape silently discards a filled-in form
category: Frontend
severity: Medium
source: UX Audit §14
status: Closed (commit 4181d45)
---

# Register reseller — Escape silently discards a filled-in form

**Page/component**: Setup → Resellers → Register reseller dialog — `ui/src/features/setup/resellers/RegisterResellerForm.tsx`

## Problem
Typing into the dialog (10+ fields: name, reseller ID, contact email, subsidiaries, webhook endpoints, delivered statuses) and pressing Escape closes it immediately and silently, with no "discard changes?" prompt. Reopening confirms the data is genuinely gone, not just hidden.

## Why it matters
A reflexive or accidental Escape on a long form loses everything typed with zero warning.

## Recommended fix
Only close silently while the form is still empty; once any field has a value, confirm before discarding.

## Acceptance criteria
- [ ] Pressing Escape on an empty Register reseller form closes it as today
- [ ] Pressing Escape with any field filled in prompts for confirmation before discarding

## Resolution (2026-12-24)

Escape on Register reseller with any field filled now confirms before discarding. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
