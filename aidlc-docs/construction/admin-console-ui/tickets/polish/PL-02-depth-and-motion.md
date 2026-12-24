---
id: PL-02
title: Give surfaces real depth and give state changes real motion
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24)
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
