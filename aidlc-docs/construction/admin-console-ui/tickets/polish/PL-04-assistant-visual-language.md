---
id: PL-04
title: Give the AI-assisted parts of the app a consistent, distinct visual language
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24), observed directly on /setup/erp-types/sap-s4 Overview and Field Mapping
status: Closed (commit b51beff)
---

# Give the AI-assisted parts of the app a consistent, distinct visual language

**Related**: [FE-14](../frontend/FE-14-assistant-boxes-standardize.md) already tracks
making the three assistant boxes behave consistently (same inline-proposal pattern,
accept/discard). This ticket is the matching *visual* half — do them together, not one
then the other, since FE-14's rebuild is the natural point to also apply this.

## Problem

`tokens.css` already defines a dedicated accent pair for this — `--acc`/`--accs` ("acc:
assistant accent and its tint", per the file's own comment) — and the top nav's
"Assistant" link already uses a sparkle icon in the brand accent color. But signed in and
opened the Overview tab's "Change the SAP S/4HANA setup" box and Field Mapping's "Ask
about this mapping" panel live: both render as a completely plain panel — same border,
same background, same text color as every other panel on the page. Neither the sparkle
icon nor the `--acc`/`--accs` tokens appear anywhere in them. There is nothing on either
screen that visually signals "this box is different — it's where you talk to an
assistant" until you start typing into it.

## Why it matters

This product has a real, working differentiator — three places where an operator can
describe a change in plain language instead of hand-building it field by field (BE-02,
BE-13's real extraction work). Today none of that is visually legible at a glance; a user
scanning the page sees three identical gray boxes and has to read the placeholder text to
discover which one is "smart." A consistent accent treatment (subtle tinted background or
border using the already-defined `--acc`/`--accs` tokens, the same sparkle icon used in
the nav) would make every AI-assisted entry point recognizable at a glance, the same way
Linear's and Notion's AI-assisted inputs use one consistent accent color site-wide so a
user learns the pattern once.

## Recommended fix

- Define one small "assistant box" treatment using `--acc`/`--accs` (e.g. a subtly tinted
  background or left border, plus the sparkle icon already used in the top nav, placed
  consistently relative to the box's heading) and apply it to all three boxes: Overview's
  change-request box, the connection-level "Propose change" box, and Field Mapping's
  "Ask about this mapping" panel.
- Reuse the connection-level box's existing interaction pattern (it's already the best of
  the three per FE-14's own note) as the reference the visual treatment is designed around
  — this ticket's output should look native to that box, not bolted on.
- Apply the same sparkle icon, sized consistently, to all three box headings — right now
  only the top-nav link has it.

## Acceptance criteria

- [ ] All three assistant boxes (Overview, connection-level, Field Mapping) share one
      visually consistent accent treatment, visibly distinct from an ordinary panel, at a
      glance and before any text is typed.
- [ ] The same sparkle icon marks all three box headings and the top-nav "Assistant" link.
- [ ] The treatment is legible in both light and dark theme and with both brand colors
      (teal/blue) — `--acc`/`--accs` already have light/dark values; confirm the blue brand
      variant doesn't need its own override.

## Resolution (2026-12-25)

Done together with FE-14, as this ticket asks.

- **One shared treatment, defined once**: added an opt-in `accent` prop to the shared
  `Panel` component (`ui/src/components/Panel/Panel.tsx` /
  `Panel.module.css`) — `border-color: var(--acc); background: var(--accs);` — rather than
  repeating the rule per feature. The connection-level box (not a `Panel`, a plain
  `.assistant` div in `ui/src/features/setup/connections/Connections.module.css`) already
  had `border: 1px solid var(--acc)`; added the matching `background: var(--accs)` there so
  all three read as the same treatment.
- **Sparkle icon**: added `ui/src/components/SparkleIcon` (a small inline SVG, `currentColor`
  fill, colored via `var(--acc)`), exported from `ui/src/components/index.ts`. Placed it
  directly in front of all three box headings: Overview's and Field Mapping's (both render
  through `MappingChatPanel`, so one change covers both: its `Panel`'s `title` is now an
  icon + text span, with `accent` set), and the connection-level box's own `<h3>` in
  `OwnChanges.tsx`. No stray whitespace was introduced into any heading's `textContent` (the
  icon and text are adjacent in JSX, spaced by CSS `gap`, not a literal space) — confirmed
  by the existing tests that filter headings by exact `textContent` (`FieldMappingPage.test.tsx`,
  `FieldDetail.test.tsx`), which still pass unchanged.
- **Top-nav icon**: confirmed directly in `ui/src/app/TopBar.tsx` that there is no
  "Assistant" nav link at all right now (PL-06 had already found this — FE-18 removed it
  before PL-06's base commit). Re-adding that link is out of scope for this ticket; the
  sparkle was still applied consistently to all three boxes per the ticket's fallback
  instruction.
- **Legibility across theme/brand**: verified live against the running dev server (real
  app, signed in, both pages, not a mockup) — screenshots taken for light/dark theme on all
  three boxes (ERP connections' "Fix something for this connection", ERP type Overview's
  "Change the SAP S/4HANA setup", and Field Mapping's "Ask about this mapping"), plus the
  connection-level box under `data-brand="blue"` in both themes. In every case the
  accent-tinted panel is clearly distinct from the ordinary white/dark panels around it,
  and text inside it (ink on `--accs`) stays well above comfortable contrast. `--acc`/
  `--accs` are not touched by `[data-brand="blue"]` in `ui/src/styles/tokens.css` (only
  `--brand`/`--brandh`/`--soft`/`--onb` are), so the blue variant needed no override — the
  indigo/lavender assistant accent and the blue brand color sit next to each other without
  clashing. There is no runtime brand-switcher UI in the app yet (`data-brand` was set
  directly for this check), consistent with tokens.css being the only place this variant
  exists so far.

Verified: `cd ui && npm run check` passes in full (typecheck, eslint --max-warnings 0,
stylelint, prettier --check, vitest — 144/144 tests). The `accent` prop on `Panel` is
additive and opt-in (defaults unset), so none of the ~25 other `<Panel>` call sites in the
app are affected.
