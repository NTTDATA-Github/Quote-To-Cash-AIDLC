---
id: DS-02
title: Signal that ERP types' technical tabs are IT-only
category: Design
severity: Medium
source: UX Audit §15
status: Closed (commit 4181d45)
---

# Signal that ERP types' technical tabs are IT-only

**Page/component**: Setup → ERP types → Status rules, Errors and retries, Request tester

## Problem
These three tabs show raw ERP status codes, literal HTTP semantics, and a "Copy as cURL" action — accurate and useful for whoever configures integrations, but nothing on these tabs or on Setup's landing page tells a non-technical visitor that this section is different in kind from the rest of the app, which otherwise translates the same jargon into plain language everywhere else.

## Why it matters
A project-docs search found no stated intended audience for these tabs, so whether this is a deliberate scope decision or an open gap is currently undocumented either way. Without a signal, a non-technical user may assume the whole app is this dense, or may try to self-serve on a screen that was never meant for them.

## Recommended fix
Add a short, visible note on these tabs (or the ERP type page generally) stating this area is for technical/integration setup — copy only, no new logic.

## Acceptance criteria
- [ ] A visible note appears on Status rules, Errors and retries, and Request tester (or one shared banner above all three) stating the intended audience
- [ ] Confirm with product whether this is in fact a deliberate scope decision, and word the note accordingly

## Resolution (2026-12-24)

Added a shared `IntegrationNote` banner to Status rules, Errors and retries, and Request tester, marking them as technical/integration-only. Part of a 13-ticket quick-win batch, commit `4181d45`. Verified at the time: `tsc --noEmit`, `eslint` (no new errors beyond the 8 pre-existing, since fixed in `d761e11`), `vitest run` (97/97).
