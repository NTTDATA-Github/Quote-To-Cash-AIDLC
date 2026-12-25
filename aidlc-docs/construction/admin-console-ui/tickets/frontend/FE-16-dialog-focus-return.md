---
id: FE-16
title: No dialog returns focus to what opened it when it closes
category: Frontend
severity: Medium
source: UX Audit §18
status: Closed (commit 4181d45)
---

# No dialog returns focus to what opened it when it closes

**Page/component**: The shared `Dialog` component — `ui/src/components/Dialog/Dialog.tsx`, used by Register reseller, Update sign-in, and other modal flows

## Problem
The component's own comment claims focus is handled correctly, but there is no code that restores focus to the triggering element after close. Confirmed live on two separate dialogs (one route-based, one not): both lose focus to `<body>` instead of returning it to the button or link that opened them. Since both dialogs share the same defect despite different routing behaviour, this points to the shared component, not either page — likely affecting every dialog built from it.

## Why it matters
Returning focus on close is standard ARIA modal-dialog behaviour. Without it, closing any dialog silently drops keyboard and screen-reader users back at the top of the document with no sense of where they are.

## Recommended fix
Have `Dialog` store the element that had focus when it opened and restore it on close.

## Acceptance criteria
- [ ] Closing any dialog built from the shared `Dialog` component (via Escape, Close button, or action) returns focus to the element that opened it
- [ ] Verified on at least two different dialogs, one route-based and one not

## Resolution (2026-12-24)

The shared Dialog restores focus to what opened it on close. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
