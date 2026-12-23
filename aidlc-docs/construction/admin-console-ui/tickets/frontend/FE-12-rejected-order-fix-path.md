---
id: FE-12
title: A rejected order found via Orders has no visible path to a fix
category: Frontend
severity: Medium
source: UX Audit §13
---

# A rejected order found via Orders has no visible path to a fix

**Page/component**: Orders detail for a rejected order — `OrderDetailView.tsx`

## Problem
A rejected order's detail page only offers "Resend update" and "Download PO file" — neither addresses the actual rejection reason shown just below. There's no visible "retry," "edit," or link to wherever that gets fixed.

## Why it matters
A user who finds a rejected order by searching Orders directly (rather than arriving via Conflicts) hits a dead end — the page explains what's wrong but offers nothing to do about it from where they are.

## Recommended fix
If the order belongs to an open conflict cause, link to it directly from the order detail page.

## Acceptance criteria
- [ ] A rejected order's detail page links to its conflict cause when one exists
