---
id: PL-02
title: Give surfaces real depth and give state changes real motion
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24)
status: Closed (commit 10f0e38)
---

# Give surfaces real depth and give state changes real motion

**Related**: needs [PL-01](PL-01-design-foundations.md)'s elevation and motion tokens first.

## Problem

Walking `/orders`, `/conflicts`, `/setup/subsidiaries`, and the Connect wizard live: every
raised surface — side panels, detail cards, the profile-menu dropdown, dialogs — sits at
the same visual depth as the page behind it, separated only by a 1px `--line` border and a
slightly different background (`--raised` vs `--surface`). Nothing elevates. Opening the
profile menu, switching a tab (Field Mapping's "What we put into SAP" / "What we read back
from SAP"), expanding a conflict group, or opening a dialog all happen with a hard,
instant cut — no fade, no slide, no scale.

This isn't about decoration: a dropdown or dialog with no shadow and no entrance motion
reads as *part of the page* rather than *floating above it*, which is disorienting the
instant two of them could ever overlap (a dialog opened from inside a dropdown, a toast
appearing over a panel). It's also simply what distinguishes a "finished" product UI from
a prototype — compare the Field Mapping screen's own `.module.css` (already the most
visually ambitious screen in the app, with its pill-based "MADE FROM"/"HOW" controls) to
how a flat panel with no shadow currently sits right next to it with no visual separation
at all between "floating control" and "static background."

## Why it matters

This is the single highest-leverage, lowest-risk change in the whole polish pass: it
touches no logic, no state, no data — purely how already-correct components render and
transition — and it's visible on every single screen in the app at once.

## Recommended fix

- Apply PL-01's elevation tokens to: `Dialog`, the profile-menu dropdown, any `Panel`
  variant already used as a "floating" surface (vs. an inline card that's meant to look
  flush with the page — not every `Panel` usage should get a shadow; judge each by whether
  it visually floats above or sits flush with the page today).
- Add enter/exit transitions (opacity + a small translate, per PL-01's duration/easing
  tokens) to: `Dialog` open/close, the profile-menu dropdown, and tab-panel switches
  (Field Mapping's two tab rows, the ERP type detail's six tabs).
- Add a subtle transition to interactive hover/focus states that currently snap instantly
  — row hover in `Table`, button hover, the left-nav subsidiary/reseller list selection
  highlight seen on `/setup/subsidiaries`.
- Keep it restrained: short durations (per PL-01), no bounce/elastic easing, nothing that
  would feel slow on a screen an operator re-triages dozens of times a day.

## Acceptance criteria

- [ ] `Dialog` and the profile-menu dropdown render with visible elevation (shadow) and
      animate in/out rather than appearing/disappearing instantly.
- [ ] Switching tabs on the ERP type detail page and Field Mapping's two tab rows
      transitions rather than hard-cutting.
- [ ] Table row hover and the left-nav list-item selection state (seen on
      `/setup/subsidiaries`, `/orders`) transition smoothly.
- [ ] Verified in both light and dark theme — elevation must be visible in both, not just
      one.

## Resolution (2026-12-25)

PL-01 had already given `Dialog` its elevation (`--elevation-lg`) and a `dialog-in` enter
animation as its own worked example, so this ticket covers what PL-01 didn't: the
profile-menu dropdown, tab-panel switches, and the hover/focus transitions, all using
PL-01's existing tokens — no new token was added or invented.

**Profile-menu dropdown** (`ui/src/app/ProfileMenu.module.css`,
`ui/src/app/ProfileMenu.tsx`): swapped its hand-written `box-shadow` literal for
`--elevation-md` (the "floating surface" level — a dropdown, like PL-01's own comment
calls out). Added a `menu-in` fade+translateY entrance
(`--duration-base`/`--ease-emphasized`, matching `Dialog`'s own entrance treatment) and a
`menu-out` exit (`--duration-fast`/`--ease-standard`, quicker — closing should feel
snappier than opening). The component keeps the dropdown mounted for `--duration-fast`
after a close request (Escape, an outside click, or toggling the avatar button closed)
so the exit animation can actually play, instead of being unmounted before any frame of it
renders.

**Tab-panel switches**: Field Mapping's two Segmented rows (direction: "What we put
into"/"What we read back"; scope: standard template/this connection) and the ERP type
detail page's six route tabs all swapped their panel content with a hard cut.
- `ui/src/features/setup/erp-types/mapping/FieldMappingPage.tsx` now keys `MappingList` on
  `direction` and folds `scope` into `FieldDetail`'s existing remount key, so both toggles
  make their panel remount and replay its entrance.
- `ui/src/features/setup/erp-types/mapping/Mapping.module.css` gives `.listPanel` and
  `.detail` a `panel-in` fade+translateY on mount (`--duration-base`/`--ease-standard` —
  the panel-switch duration/easing PL-01's tokens name for this, distinct from
  `--ease-emphasized`, which is reserved for a surface entering the screen like a dialog
  or dropdown, not a same-surface content swap).
- `ui/src/features/setup/erp-types/ErpTypeLayout.tsx` wraps `<Outlet />` in a `div` keyed
  on the route pathname (via `useRouterState`, the same pattern `AppShell.tsx` already
  uses) with the same `panel-in` animation in
  `ui/src/features/setup/erp-types/ErpTypeLayout.module.css`, so switching any of the six
  tabs (Overview, Field mapping, Status rules, Errors and retries, Request tester, JSON)
  replays it. Switching the version picker (a search-param change, not a path change)
  deliberately does not retrigger it.

**Hover/focus transitions** — one rule each, in the component's own CSS Module, so PL-07
(table/icon polish) has a single clean place to extend:
- `ui/src/components/Table/Table.module.css`: `tbody tr` row hover now has a
  `background-color` transition (`--duration-fast`/`--ease-standard`) instead of an
  instant snap. `Button`'s hover transition already existed from PL-01's own worked
  example and needed no change.
- `ui/src/components/NavList/NavList.module.css`: the shared left-nav row (used by
  `/setup/subsidiaries`, `/setup/resellers`, and `/orders`) now transitions its
  `background`/`box-shadow` on both plain hover and the `[data-status="active"]`
  selection highlight.
- `ui/src/components/Segmented/Segmented.module.css` and
  `ui/src/components/TabNav/TabNav.module.css`: the two other "tab-row"-shaped controls
  (Field Mapping's direction/scope toggle, and every route-based `TabNav`, including the
  ERP type detail's six tabs and Setup's top tabs) now transition their active-state
  background/color/border instead of snapping, for the same reason `Button` already does.

**`Panel`**: left untouched. Every current `<Panel>` usage is an inline page-section card
that sits flush with the page (confirmed by walking all 24 call sites) — none float above
other content — so per the ticket's own guidance ("not every `Panel` usage should get a
shadow"), none qualify for elevation.

**Deliberately out of scope**: `Dialog`'s own close path (the × button and Escape) was
*not* given a matching exit animation. Doing so correctly — keeping the dialog mounted
during the exit — is not safe to add without either (a) changing the "parent unmounts on
`onClose`" contract that all 9 `Dialog` call sites rely on (several call the same `onClose`
directly from a mutation's `onSuccess`, bypassing `Dialog` entirely, so `Dialog` can't
intercept every close path), or (b) delaying the real `onClose` behind an `animationend`
event, which doesn't fire in jsdom and would hang/break `TopBar.test.tsx`'s existing
"closes the menu from its close button" assertion (an immediate, synchronous
`not.toBeInTheDocument()` check) for PL-06's mobile drawer, which renders through this
same `Dialog`. Both are a bigger, riskier change than this ticket's "restrained, no logic
changes" scope calls for. `Dialog`'s entrance animation and `--elevation-lg` shadow (from
PL-01) stand as-is.

`SearchBox`'s results dropdown was left alone too — it's a floating surface like the
profile menu, but the ticket names "the profile-menu dropdown" specifically, not search.

Verified clean: `cd ui && npm run check` (tsc --noEmit, eslint --max-warnings 0,
stylelint, prettier --check, vitest run) — exit 0, 144/144 tests across 28 files, no
lint/stylelint errors, no formatting diffs. Not verified in an actual browser (no browser
tool was available in this session) — the CSS was checked by reading how `--elevation-sm/
md/lg` and the badge-role tokens already differ between `:root,[data-theme="light"]` and
`[data-theme="dark"]` in `tokens.css`, and every new rule here draws only on existing
`--duration-*`/`--ease-*`/`--elevation-*` custom properties, which are already
theme-aware (the elevation ones) or theme-independent (the motion ones) by construction —
nothing new was hand-picked per theme.

Files changed: `ui/src/app/ProfileMenu.module.css`, `ui/src/app/ProfileMenu.tsx`,
`ui/src/components/Table/Table.module.css`, `ui/src/components/NavList/NavList.module.css`,
`ui/src/components/Segmented/Segmented.module.css`,
`ui/src/components/TabNav/TabNav.module.css`,
`ui/src/features/setup/erp-types/mapping/FieldMappingPage.tsx`,
`ui/src/features/setup/erp-types/mapping/Mapping.module.css`,
`ui/src/features/setup/erp-types/ErpTypeLayout.tsx`,
`ui/src/features/setup/erp-types/ErpTypeLayout.module.css`.
