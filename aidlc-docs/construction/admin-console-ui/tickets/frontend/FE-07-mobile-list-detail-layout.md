---
id: FE-07
title: On mobile, a selected item's detail renders below the entire list
category: Frontend
severity: High
source: UX Audit §9
status: Closed (commit 42f7e94)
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

## Resolution (2026-12-24)
Fixed the shared root cause once, in both `Orders.module.css` and `Connections.module.css`: neither
`.layout` nor its children had any `order` or conditional visibility, so the list always rendered first
in DOM/visual order when wrapped at narrow widths, whatever was selected.

- `OrdersPage.tsx` / `ConnectionsPage.tsx` now add a `.selected` class to `.layout` only when the route
  carries an explicit `orderId` / `connectionId` (i.e. the user tapped something, not the implied
  first-item default shown on the bare index route).
- Under a new `@media (width <= 640px)` rule (matching the breakpoint convention already used in
  `Conflicts.module.css`), `.selected` hides the list (`.aside` / `.list`) entirely and reveals a
  "← Back to orders" / "← Back to ERP connections" link placed at the top of the detail pane. On wider
  viewports the rule never matches, so desktop/tablet behaviour (list and detail side by side) is
  unchanged, and the back link is permanently hidden since the list is already visible there.
- The back link for Orders preserves the current search/filter params (`<Link to="/orders" search={search}>`)
  so returning to the list doesn't lose the user's filters; the connections one goes to the plain
  `/setup/connections` index.
- This is a pure CSS/DOM-structure fix — no change to data fetching, routing params, or either page's
  existing desktop behaviour.

Added `src/features/orders/OrdersPage.test.tsx` ("marks the layout as a single-order view…") and a new
`src/features/setup/connections/ConnectionsPage.test.tsx` covering: the `.selected` class and back link
appear only once an item is explicitly selected, not on the bare index route; and the back link's `href`
is correct. (jsdom doesn't evaluate `@media`, so these tests verify the DOM/class contract the CSS rule
depends on, not the rendered pixel layout — the CSS was checked by hand against the stylelint-clean
module files, following the same `@media (width <= Npx)` pattern already in use elsewhere.)

Verified: `npm run check` passes (typecheck, eslint --max-warnings 0, stylelint, prettier --check, vitest).
