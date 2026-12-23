---
id: FE-11
title: "\"Show all N in Orders\" filters by subsidiary, not by the cause"
category: Frontend
severity: Medium
source: UX Audit §12
---

# "Show all N in Orders" filters by subsidiary, not by the cause

**Page/component**: Conflicts group detail's "Show all N in Orders" link

## Problem
The link carries only `problem=true` and the cause's subsidiary — nothing identifying the specific cause. Opening it shows every problem order for that subsidiary, including orders held for an entirely different cause, mixed into the list the "N" promised.

## Why it matters
A user expecting "the N orders affected by this specific problem" instead gets a broader, unlabeled mix, with no way from Orders to tell which listed orders actually belong to the cause they came from.

## Recommended fix
Either carry the specific cause ID through as its own filter on the Orders page, or relabel the link to make clear it's a broader subsidiary view, not a scoped one.

## Acceptance criteria
- [ ] Clicking "Show all N in Orders" shows exactly the N orders for that specific cause, or the link's label makes clear it shows a broader set
