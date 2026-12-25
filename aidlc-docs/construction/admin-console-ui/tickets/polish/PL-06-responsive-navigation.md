---
id: PL-06
title: Top nav has no real mobile pattern — it wraps instead of collapsing
category: Polish
severity: High
source: UI/UX polish-pass audit (2026-12-24), observed directly at 375px width
status: Closed (commit a2400ae)
---

# Top nav has no real mobile pattern — it wraps instead of collapsing

**Related**: [DS-01](../design/DS-01-conflicts-mobile-breakpoint.md) (Conflicts table at
mobile width) and [FE-07](../frontend/FE-07-mobile-list-detail-layout.md) (mobile
list/detail stacking) already cover mobile layout bugs on individual pages. This ticket is
the one above all of them: the primary nav itself, present on every single page.

## Problem

Resized the live app to a 375px mobile viewport (iPhone-class width) and loaded `/orders`:
the top nav has no collapse behavior at all. The nav links (`Conflicts`, `Orders`,
`Assistant`, `Setup`) simply wrap onto a second line once they run out of horizontal room,
pushing the search box and profile avatar down with them, and `Setup` wraps alone onto its
own row below the others — there is no hamburger menu, no overflow drawer, no narrowed
logo/wordmark, nothing that treats narrow width as a distinct layout rather than letting
flexbox/grid wrap do whatever it does by default.

## Why it matters

This is the one piece of chrome present on literally every screen in the app, so its
mobile behavior sets the ceiling for how professional the whole product can feel on a
narrow viewport — no per-page fix (DS-01, FE-07) can compensate for primary navigation
that visibly breaks before the page content even starts. Every mainstream SaaS admin
console (Linear, Stripe, Notion, Vercel) collapses its primary nav to a menu/drawer well
before this point; wrapping text in the nav bar is not a pattern any of them use.

## Recommended fix

- Below a defined breakpoint, collapse the nav links (`Conflicts`, `Orders`, `Assistant`,
  `Setup`) into a single menu button (hamburger or similar) that opens a drawer or sheet
  listing them — same general shape as how `Setup`'s own sub-tabs (`ERP types`, `ERP
  connections`, `Subsidiaries`, `Resellers`) might need to nest inside it.
- Keep the logo/wordmark, search box (or a search icon that expands it), and profile
  avatar visible at all widths — only the primary nav links collapse.
- Verify against the conflict-count badge (`99+`) and the already-known Conflicts
  mobile-table issue (DS-01) — this ticket's fix shouldn't be blocked by DS-01, but the two
  should be checked together once both exist, since DS-01's fix is on the page this nav
  sits above.

## Acceptance criteria

- [ ] At 375px and 480px widths, the top nav never wraps onto a second line — it collapses
      to a menu pattern instead.
- [ ] The collapsed menu is reachable and operable with keyboard and touch, and lists every
      primary nav item including `Setup`'s own sub-navigation.
- [ ] Logo, search, and profile avatar remain visible and usable at every width down to
      375px.

## Resolution (2026-12-25)

Below `@media (width <= 640px)` (the mobile breakpoint already used by `Orders.module.css`,
`Conflicts.module.css` and `Connections.module.css`), `TopBar`'s `.mainNav` (`Conflicts`,
`Orders`, `Setup`) is hidden and a menu button appears instead. It opens the existing
`Dialog` component (native `<dialog>`, focus-trapped, Escape-to-close) listing the same
links plus `Setup`'s four sub-tabs (`ERP types`, `ERP connections`, `Subsidiaries`,
`Resellers`) nested right below the `Setup` row; clicking any link in the drawer navigates
and closes it. (`Assistant` was removed from the nav entirely by FE-18 before this ticket's
base commit, so there is currently nothing by that name to collapse — the drawer is built
from the same data the desktop `.mainNav` renders, so it will pick up an `Assistant` entry
automatically if a later ticket adds one back.)

The brand/logo, search box and profile avatar stay visible at every width. The brand
wordmark gets `min-width: 0` + ellipsis truncation at this breakpoint (a safety margin, not
the primary fix) and `SearchBox`'s fixed 280px width/`Ctrl K` hint shrink to 120px with the
hint hidden, since otherwise there isn't enough horizontal room at 375px for the search box,
menu button and avatar together. `.row` switches to `flex-wrap: nowrap` at this breakpoint
so nothing can fall back to wrapping onto a second line.

Added `src/app/TopBar.test.tsx`: the menu button's `aria-expanded` state, that the opened
drawer lists every primary link and all four Setup sub-tabs, that clicking a drawer link
navigates and closes the drawer, that the close button closes it, and that search/profile
controls stay reachable alongside the trigger. As with FE-07, jsdom doesn't evaluate
`@media`, so these verify the DOM/ARIA contract; the no-wrap-at-375/480px layout was checked
by hand against the stylelint-clean module files.

Verified: `npm run check` — `tsc --noEmit`, `eslint --max-warnings 0`, `stylelint`,
`prettier --check`, `vitest run` (24 files, 134 tests, all passing) — exit 0.
