---
id: PL-01
title: Design-system foundations — spacing, radius, elevation, and motion tokens
category: Polish
severity: High
source: UI/UX polish-pass audit (2026-12-24), live walkthrough of /login, /conflicts, /orders, /setup/subsidiaries, /setup/erp-types, /setup/erp-types/sap-s4/mapping
status: Closed (commit 0301150)
---

# Design-system foundations — spacing, radius, elevation, and motion tokens

**Related**: prerequisite for [PL-02](PL-02-depth-and-motion.md), [PL-03](PL-03-empty-loading-error-states.md),
[PL-04](PL-04-assistant-visual-language.md), [PL-05](PL-05-branded-shell-screens.md),
[PL-07](PL-07-iconography-and-table-polish.md) — build this once, not in each of those.

## Problem

`ui/src/styles/tokens.css` is a genuinely solid foundation — light/dark themes, two brand
variants, and a well-named badge-role palette (`nf/nb`, `pf/pb`, `sf/sb`, `wf/wb`, `df/db`)
that every status badge in the app already draws from consistently. But it covers **color
only**. There is no spacing scale, no radius scale, no shadow/elevation scale, and no
motion (duration/easing) tokens anywhere in the codebase — confirmed: no `box-shadow`
outside one-off component CSS, no `transition` property in `base.css`, and spacing values
are hand-picked per `.module.css` file (`8px`, `12px`, `16px`, `20px`, `24px` all appear as
literals across different components with no shared scale).

The result, confirmed by walking the live app: every surface is flat — pages, cards, and
dialogs are distinguished only by background color and a 1px border, with no depth cue
anywhere (no shadow on a `Dialog`, a dropdown, or the raised panels on `/orders` and
`/setup/erp-types`). State changes (opening the profile menu, switching tabs, expanding a
row) are instant with no transition. This isn't a bug in any one component; it's that
there's no shared token for any of these to draw from, so nothing can be fixed one
component at a time — same "build the capability once" shape as BE-14's email loop.

## Why it matters

Every other polish ticket in this batch (depth, motion, empty states, the assistant boxes,
the login screen, table polish) needs a spacing/radius/elevation/motion scale to build on.
Without one first, each of those tickets would invent its own one-off values, and the app
would end up with five different shadow depths and three different transition speeds
instead of one coherent visual language — the exact problem BE-14/BE-10 avoided by building
one shared email capability instead of three.

## Recommended fix

Extend `tokens.css` (not replace it — keep every existing color token as-is) with:

- **Spacing scale**: a small set of step values (e.g. 4/8/12/16/24/32/48px) as CSS custom
  properties, replacing the hand-picked literals in `.module.css` files over time (this
  ticket adds the tokens; it doesn't have to migrate every existing file in one pass).
- **Radius scale**: 2–3 steps (e.g. a tight radius for inputs/buttons, a larger one for
  cards/dialogs) — today's radius values are also ad hoc literals.
- **Elevation scale**: 2–3 shadow levels for light and dark themes separately (a shadow
  that reads correctly on `--surface`/`--raised` in light mode will look wrong, or
  invisible, on dark backgrounds without its own definition — don't reuse one value for
  both themes).
- **Motion tokens**: a short list of durations (e.g. 120ms for micro-interactions like
  hover/focus, 200ms for panel/dialog transitions) and 1–2 easing curves. Keep it small —
  a product like this (dense, data-heavy, operator-facing) reads as more professional with
  *fewer, snappier* transitions than with elaborate animation; look at how Linear and
  Stripe's dashboard both use short, consistent transitions rather than decorative ones.

Document the scale at the top of `tokens.css` the same way the existing comment block
explains the color roles, so the "why doesn't this token exist" question doesn't come up
again per component.

## Acceptance criteria

- [ ] `tokens.css` defines named spacing, radius, elevation, and motion-duration/easing
      custom properties, for both light and dark themes where the value needs to differ
      (elevation).
- [ ] At least one real component in each of `components/` (e.g. `Button`, `Dialog`,
      `Panel`) is migrated to use the new tokens, as a working example for the tickets that
      follow — this ticket doesn't need to migrate every component in the app.
- [ ] No existing color token, class name, or component API changes — this is additive.

## Resolution (2026-12-24)

Extended `ui/src/styles/tokens.css` (and only that file, plus the three component CSS
Modules called out below) — no existing color token, selector, or component API changed.

**Spacing** — 7-step scale in `:root`, theme-independent:
`--space-1: 4px`, `--space-2: 8px`, `--space-3: 12px`, `--space-4: 16px`,
`--space-5: 24px`, `--space-6: 32px`, `--space-7: 48px`.

**Radius** — 4 steps in `:root`, theme-independent:
`--radius-sm: 6px` (compact controls — tags, inline chips),
`--radius-md: 8px` (inputs/buttons),
`--radius-lg: 12px` (cards/dialogs/panels),
`--radius-pill: 999px` (fully-rounded controls — segmented controls, status pills).

**Elevation** — 3 levels, defined separately per theme inside the existing
`:root, [data-theme="light"]` and `[data-theme="dark"]` blocks (dark values are
meaningfully more opaque — a light-mode shadow is nearly invisible against a dark page):
- `--elevation-sm` (subtle lift / hover on a flat surface):
  light `0 1px 3px rgb(13 16 23 / 8%)`, dark `0 1px 3px rgb(0 0 0 / 28%)`
- `--elevation-md` (floating surfaces — dropdowns, popovers, menus):
  light `0 8px 24px rgb(13 16 23 / 12%)`, dark `0 8px 24px rgb(0 0 0 / 40%)`
- `--elevation-lg` (modal surfaces — dialogs):
  light `0 16px 48px rgb(13 16 23 / 20%)`, dark `0 16px 48px rgb(0 0 0 / 55%)`

**Motion** — in `:root`, theme-independent:
`--duration-fast: 120ms` (micro-interactions — hover, focus, color changes),
`--duration-base: 200ms` (panel/dialog open-close),
`--ease-standard: cubic-bezier(0.4, 0, 0.2, 1)` (default, for most transitions),
`--ease-emphasized: cubic-bezier(0.2, 0, 0, 1)` (surfaces entering the screen).

A doc comment block at the top of `tokens.css`, matching the existing color-roles comment
style, explains what each group is for and when to reach for which step — intentionally
kept to a short scale (fewer, snappier values) per the ticket's Linear/Stripe note.

**Working examples** (one per the acceptance criteria, in `ui/src/components/`):
- `Button/Button.module.css`: base `.button` now uses `--space-3` (horizontal padding),
  `--radius-md`, and a `--duration-fast`/`--ease-standard` transition on
  background/opacity (previously instant hover/disabled state).
- `Panel/Panel.module.css`: `.panel`, `.head`, `.flush > .head`, `.actions` now use
  `--space-2`/`--space-3`/`--space-4` and `--radius-lg` in place of the equivalent literal
  pixel values.
- `Dialog/Dialog.module.css`: `.dialog` now uses `--space-5`, `--radius-lg`, and
  `--elevation-lg` in place of its one-off `box-shadow`/`border-radius`/`padding`
  literals; added a `dialog-in` keyframe animation (`--duration-base`/`--ease-emphasized`)
  on the native `<dialog>`'s always-set `open` attribute, as the first real use of the new
  motion tokens.

Values were chosen to match what the app already does informally — e.g. the new
`--elevation-md`/`--elevation-lg` exactly reproduce `ProfileMenu`'s and `Dialog`'s prior
hand-written shadow values, and `--radius-lg` matches `Dialog`/`Panel`'s existing `12px` —
so this lands as a naming/consolidation step, not a visual change, for every value that had
a prior literal equivalent.

Verified clean: `npm run check` (typecheck, eslint --max-warnings 0, stylelint, prettier
--check, vitest run) — 97/97 tests pass, 0 lint/stylelint errors, no formatting diffs.

Files changed: `ui/src/styles/tokens.css`, `ui/src/components/Button/Button.module.css`,
`ui/src/components/Dialog/Dialog.module.css`, `ui/src/components/Panel/Panel.module.css`.
