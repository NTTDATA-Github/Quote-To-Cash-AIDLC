---
id: PL-07
title: Standardize iconography and polish dense tables/pill controls
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24), observed directly on /orders, /conflicts, /setup/erp-types/sap-s4/mapping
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
