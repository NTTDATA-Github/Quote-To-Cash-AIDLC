---
id: PL-01
title: Design-system foundations — spacing, radius, elevation, and motion tokens
category: Polish
severity: High
source: UI/UX polish-pass audit (2026-12-24), live walkthrough of /login, /conflicts, /orders, /setup/subsidiaries, /setup/erp-types, /setup/erp-types/sap-s4/mapping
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
