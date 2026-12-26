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

- [x] No `validateDOMNesting` warning appears in the console on any page using `CopyId`.
- [x] Visual layout is unchanged (this is a semantic-element fix, not a restyle).

## Resolution

Changed the wrapping element from `<p>` to `<div>` in both places that wrap `CopyId`:
- `src/features/setup/subsidiaries/parts.tsx`'s `DetailHeader` (shared by both
  `SubsidiaryDetailView.tsx` and `ResellerDetailView.tsx` — the subtitle line each passes
  it already includes a `CopyId`).
- `src/features/orders/OrderDetailView.tsx`'s own `<p className={styles.ourOrder}>`
  wrapping its `CopyId`.

Both `.subtitle` and `.ourOrder` CSS classes set their own `margin-top` and rely on no
other `<p>`-specific default — and the project's own global reset
(`src/styles/base.css`) already zeroes `p`/`div` margins anyway — so swapping the element
is visually a no-op, confirmed by `npx tsc --noEmit`, `npx eslint .`, and the full
`npx vitest run` (166 tests, unchanged pass count) all staying clean.

Added `src/features/setup/subsidiaries/CopyId.nesting.test.tsx`: a real regression test
(there wasn't one before — these detail views had zero test coverage at all) that renders
the actual subsidiary, reseller, and order detail pages through `renderApp` (the same
whole-app-with-fixtures harness `SubsidiariesPage.test.tsx` already uses) with a
`console.error` spy, and asserts no `validateDOMNesting` message was logged on any of the
three. Confirmed the test actually catches the bug, not just that it passes: reverted
`parts.tsx`/`OrderDetailView.tsx` locally and reran — the test failed with the real
`validateDOMNesting` warning in its `console.error` calls, then restored the fix and
reconfirmed green.
