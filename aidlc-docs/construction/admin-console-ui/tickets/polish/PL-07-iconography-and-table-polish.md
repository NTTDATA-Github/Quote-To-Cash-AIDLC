---
id: PL-07
title: Standardize iconography and polish dense tables/pill controls
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24), observed directly on /orders, /conflicts, /setup/erp-types/sap-s4/mapping
status: Closed (commit cae92c2)
---

# Standardize iconography and polish dense tables/pill controls

## Problem

Two related, smaller gaps found walking the live app:

1. **Iconography looks ad hoc.** Status indicators across the app use a mix of what
   appear to be plain Unicode glyphs/characters (a checkmark circle for completed timeline
   steps on `/orders`, a warning triangle for "Waiting" badges, an X for "Can't sign in,"
   a sparkle for the Assistant nav item) rather than a single consistent icon set with
   matched visual weight, stroke width, and sizing. They're functionally fine (each is
   legible and the right general shape) but don't read as drawn from one system —
   exactly the kind of small inconsistency that separates "functional" from "crafted."
2. **Dense tables and pill-based controls could read better at a glance.** The Field
   Mapping screen's "MADE FROM" source-field pills and "HOW" transform-kind pills
   (`Copy`/`Look up`/`Translate`/`Calculate`/`By condition`/`Fixed value`/`Rules`) are
   already a strong, distinctive pattern — but plain tables elsewhere (Orders' line-item
   table, the ERP type's "Connections using it" table) have no row hover state beyond
   whatever the browser does by default, and a long table has no sticky header, so a user
   scrolled partway down loses the column labels.

## Why it matters

Neither of these blocks any task, which is exactly why they're easy to defer indefinitely
— but a consistent icon system and well-handled dense tables are a large share of what
separates a genuinely polished, "someone cared about every pixel" product from a merely
functional one, especially for a data-dense, table-heavy admin console like this one.

## Recommended fix

- Pick (or confirm, if one is already a dependency) a single icon library/set and audit
  every status glyph in the app against it — replace ad hoc character-based icons with
  consistent ones at a shared stroke width and size scale.
- Add a row-hover background (using PL-01's tokens) to every data table in the app, not
  just the ones that happen to have it already.
- Add sticky table headers to any table whose rows can exceed one screen height (Orders'
  line items, Field Mapping's field list, the Resellers table).
- Extend the Field Mapping pill pattern's visual language (rounded pill, monospace value,
  tinted background) to other places in the app that currently show similar data as plain
  text or a different control shape, where doing so would make two visually-similar things
  actually look related.

## Acceptance criteria

- [ ] Every status/state icon in the app (timeline checkmarks, badge icons, nav icons)
      comes from one consistent icon set at consistent sizing.
- [ ] Every data table has a visible row-hover state.
- [ ] Tables whose content can exceed the viewport height have a sticky header.

## Resolution (2026-12-25)

**Icon library:** added `lucide-react` as a real dependency. It was the only candidate
considered seriously — consistent 24x24 stroke-based grid, tree-shakeable (each icon is
its own import, no runtime CSS or icon font), and already a near-default choice for apps
built with this stack. All icons render at the library's default `strokeWidth` (2) so the
whole app shares one stroke weight; only `size` varies with context (12px inside an
already-colored pill/badge, 14px inside a 24–28px circular dot, 16px standalone before
text, 24px for the full-panel `ErrorState` icon).

**Glyphs replaced** (ad hoc Unicode → lucide icon, by tone/meaning): success/checkmark →
`Check`, danger/X → `X` (plain) or `CircleX` (standalone, no circle already drawn around
it), warning/triangle → `TriangleAlert`, neutral → `Circle`, progress → `CircleDot`.
Replaced in: `Badge`'s `GLYPH` map and the order `Timeline`'s own copy of it (now a single
shared `TONE_ICON` map exported from `Badge.tsx`, so every tone renders the same icon
everywhere); `ErrorState`'s panel icon; the Conflicts "can't sign in" incident banner; the
connection wizard's step-list "done" mark, sign-in success mark, and dry-run
passed/warning/failed checklist; a connection's own-change proposal checks; Status Rules'
"Try values" rule trace ("matches, wins" / "no match"); and the plain-prose status lines
in Subsidiaries/Resellers ("Not set, orders held", the registered-secrets warning, the
"✓ company name in ERP" confirmation, and the tester's "saved as a test example" note).

**Sparkle icon:** replaced `SparkleIcon`'s bespoke SVG path with lucide's `Sparkles`,
keeping the component's name, API, and the assistant-accent colour (PL-04) unchanged, so
the three AI-assistant boxes now draw from the same icon set as everything else instead of
being a deliberate one-off. (There is no separate "Assistant" nav item in the current
build — the ticket's nav-sparkle example refers to these three boxes.)

**Row hover:** `Table`'s shared `tbody tr:hover` rule (PL-02) already covered every
`<table>` in the app — there is only one literal `<table>` element, inside the shared
`Table` component itself, so no other screen needed that fix. The one ad hoc "table" built
without it — Field Mapping's field list (a header row + clickable rows laid out with CSS
grid, not a real `<table>`) — now has the same hover background and transition.

**Sticky headers:** added an optional `stickyHeader` prop to `Table` (scrollable body,
`max-height: 60vh`, header `position: sticky`), turned on for Orders' "Lines" table and
the subsidiary detail "Resellers" table. Field Mapping's field list got the equivalent
treatment by hand, since it isn't built on `Table`.

**Pill pattern extension:** the app already had a shared `Code` component with
pill-styled tones (`field`, `value`) that mirror Field Mapping's own pattern — these were
introduced for Status Rules' condition editor, not invented here. Extended that existing
vocabulary to two more spots showing the same kind of data as plain monospace text: Status
Rules' "Try values" ERP field labels now use the `field` pill (matching the condition
list in the same feature), and a connection's ERP company identifiers (sales
org/channel/division, subsidiary ID, company ID) now use the `value` pill instead of bare
`<code>`. Deliberately left everything else (aggregated strings like Subsidiaries'
`companyValue`, and the many other bare `<Code>` ids throughout the app) as plain
monospace text — turning every technical identifier in the app into a pill would be the
"going overboard" the ticket explicitly warns against; these two were picked because they
sit beside, or directly parallel, an existing pill in a sibling screen of the same feature.

**Deliberately out of scope:** the `▸`/`▾` disclosure-triangle markers on `<details>`
summaries (`ErrorState`, `CopyId`) are an expand/collapse affordance, not a status icon,
and weren't touched.
