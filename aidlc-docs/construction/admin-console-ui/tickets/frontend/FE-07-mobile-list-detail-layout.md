---
id: FE-07
title: On mobile, a selected item's detail renders below the entire list
category: Frontend
severity: High
source: UX Audit §9
---

# On mobile, a selected item's detail renders below the entire list

**Page/component**: Orders — `ui/src/features/orders/OrdersPage.tsx:36-66`, `Orders.module.css:1-23`; the same pattern on ERP connections (see FE-02)

## Problem
Tapping an order at 375px does navigate, but the detail view renders after the entire order list in the page's DOM order — confirmed by scrolling past all 25 orders on the page before the selected order's timeline appeared (Orders paginates at 25; 30 orders total in this sample data). `.layout` is `display:flex; flex-wrap:wrap` with no `order` CSS property on either `.aside` (list) or `.main` (detail), so when they wrap, the list comes first. The same defect shows up on the ERP connections page (shorter list, shorter scroll, same root cause).

## Why it matters
On a phone, the single most basic action on either page — tap an item, see what happened to it — requires scrolling past the rest of the list first, with no indication anything happened until the user does.

## Recommended fix
On narrow widths, either hide the list and show only the detail (with a "back to list" control), or reorder so the detail renders first. This is a shared layout pattern between Orders and ERP connections and should be fixed once, not per page.

## Acceptance criteria
- [ ] At 375px, selecting an order or connection shows its detail without scrolling past the full list first
- [ ] A clear way back to the list is available from the detail view at this width
- [ ] Fix applies to both Orders and ERP connections
