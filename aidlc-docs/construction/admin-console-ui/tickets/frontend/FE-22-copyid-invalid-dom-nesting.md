---
id: FE-22
title: CopyId's details/summary element is nested inside a p, a real console error on every page that uses it
category: frontend
severity: Low
source: strict end-to-end walkthrough (2026-12-26) — a genuine React console warning, reproduced on Subsidiaries, Resellers, and Orders detail pages
---

# A real console error, recurring on every page with a CopyId disclosure

## Problem

Confirmed live: every page using `CopyId` (`src/components/CopyId/CopyId.tsx`, built by
DS-04 to move raw internal IDs behind a disclosure instead of full-weight header text)
logs this to the console on render:

```
Warning: validateDOMNesting(...): <summary> cannot appear as a descendant of <p>.
Warning: validateDOMNesting(...): <details> cannot appear as a descendant of <p>.
```

Reproduced on the Subsidiaries list page, a subsidiary detail page, a reseller detail
page, and an order detail page — `CopyId` is rendered inside a `<p>` in each one's
`DetailHeader`/header markup (`src/features/setup/subsidiaries/parts.tsx`,
`src/features/orders/OrderDetailView.tsx`, and wherever else `DetailHeader` is reused).

## Why it matters

Invalid HTML nesting (`<details>`/`<summary>` are not valid inside `<p>`) is a real defect,
not cosmetic — browsers auto-close the `<p>` at the point of invalid nesting per the HTML
parsing spec, which can silently split the surrounding markup in ways that don't match
the JSX structure the component author intended, and it fails any "no console errors" bar
a release checklist might set. It is also the exact kind of thing an automated test suite
checking for console errors would catch, and apparently doesn't yet.

## Recommended fix

Change the wrapping element in whichever `DetailHeader`/header component renders `CopyId`
from a `<p>` to a `<div>` (or move `CopyId` out of the paragraph it's currently inside),
and confirm the warning is gone on all four pages named above.

## Acceptance criteria

- [ ] No `validateDOMNesting` warning appears in the console on any page using `CopyId`.
- [ ] Visual layout is unchanged (this is a semantic-element fix, not a restyle).
