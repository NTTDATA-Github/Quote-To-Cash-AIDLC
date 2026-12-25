---
id: PL-05
title: Give the login page and other full-page states the product's own identity
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24), observed directly on /login
status: Closed (commit 2c063a1)
---

# Give the login page and other full-page states the product's own identity

## Problem

Opened `/login` live (signed out): it renders as one small white card, dead-centered on a
plain, mostly-empty background, with a generic "Sign in" heading and no product identity
anywhere on the page — no logo, no name, no color. This is the very first thing anyone
("operator1" included) sees before ever reaching the branded app shell (`Order-to-Cash`
name + logo mark, visible on every page once signed in). `tokens.css` already defines a
`--logo` gradient (`linear-gradient(135deg, #0d6e63 0%, #0ea5a0 55%, #22b8cf 100%)`) — it
isn't used anywhere on this screen, or, by grep, anywhere outside the small nav logo mark
itself.

The same "bare centered card, no identity" pattern likely applies to other full-page
states that exist outside the authenticated shell — a 403/forbidden page, a 404, any
top-level loading splash before the shell mounts — though this ticket's primary, confirmed
example is the login screen.

## Why it matters

A login screen is a first impression and a trust signal — generic, identity-less
auth screens are what a template or an internal tool nobody invested in looks like.
Every other screen in the app already has a confident, specific visual identity (the
`Order-to-Cash` nav lockup, the teal/blue brand system, the badge-role color language);
the one screen every single user sees first currently has none of it.

## Recommended fix

- Bring the product's identity onto `/login`: the nav's logo mark and name, and some use
  of the existing `--logo` gradient (a background treatment, an accent panel edge, or
  behind the form card) rather than a flat `--surface` background with nothing on it.
- Keep it restrained and on-brand with the rest of the app's "dense, functional, not
  flashy" character — this is an operator tool, not a consumer landing page. A subtle
  gradient wash and the existing logo lockup is likely enough; avoid illustration or
  marketing-style copy that would clash with the rest of the product's tone.
- Audit for other pre-shell / outside-the-shell screens (403, 404, a loading splash if one
  exists) and apply the same minimal identity treatment for consistency, once the login
  page's treatment is settled.

## Acceptance criteria

- [ ] `/login` shows the product's logo/name and uses the existing `--logo` gradient
      token, rather than a generic centered card on a blank background.
- [ ] The treatment works in both light and dark theme (the gradient's teal/aqua won't
      read the same on a dark background — verify, don't assume).
- [ ] Any other full-page, outside-the-shell screens found during this ticket (403/404/
      splash) get the same treatment for consistency.

## Resolution (2026-12-25)

- Extracted the nav's logo mark + name lockup out of `TopBar.tsx` into a new shared
  `BrandMark` component (`ui/src/components/BrandMark/BrandMark.tsx` +
  `BrandMark.module.css`), exported from `ui/src/components/index.ts`. `TopBar.tsx` now
  renders `<BrandMark />` inside its existing `Link` instead of the markup it used to own
  directly; the responsive truncation behaviour for narrow widths moved with it into
  `BrandMark.module.css`. No visual or behavioral change to the authenticated shell's nav.
- `LoginPage.tsx` now renders `<BrandMark />` above the sign-in card (unwrapped, since
  there's nowhere else to navigate to from `/login`), and `LoginPage.module.css` adds:
  - `.screen`: `position: relative; overflow: hidden;` so the glow below doesn't bleed
    past the viewport, background set explicitly to `var(--surface)`.
  - `.glow`: an absolutely-positioned, blurred (`filter: blur(80px)`), low-opacity
    (`opacity: 0.22`) block filled with `var(--logo)`, positioned behind the brand mark
    and card as a soft wash rather than a flat banner — restrained, per the ticket's
    "operator tool, not a landing page" guidance. No illustration, no marketing copy.
  - `.content`/`.brand`/`.card`: layout wrappers stacking the brand mark above the
    existing card, replacing the old bare `.screen > .card` structure.
- Verified the dark-theme question explicitly rather than assuming: `--logo` in
  `tokens.css` is defined once, under the `:root, [data-theme="light"]` block, and is
  **not** redefined under `[data-theme="dark"]`. Since `:root` matches the document root
  regardless of its `data-theme` attribute, the same gradient value cascades unchanged
  into dark theme — there is no separate dark-theme token to diverge from, and the
  teal→aqua gradient at 22% opacity, blurred, reads as a legible accent wash against
  both light's `--surface` (`#f7f9fc`) and dark's `--surface` (`#0d1017`): a saturated
  teal/aqua glow stays visible as a wash against a near-black background at that opacity,
  and the opaque card (`--raised`) sits on top unaffected either way, so no theme-specific
  CSS branch was needed.
- Audited for other pre-shell/outside-the-shell screens per the ticket's third bullet:
  - **404** (`PageNotFound` in `router.tsx`, using `NotBuilt`) and **route errors**
    (`RouteError` in `Feedback.tsx`) are both configured on `rootRoute`, whose own
    component is `AppShell`. `AppShell` only skips its chrome (`TopBar`) when
    `pathname === "/login"` exactly; for every other path, an unauthenticated visitor is
    redirected to `/login` before a 404 or route error could ever render, and an
    authenticated visitor sees it with the full branded `TopBar` already present. Neither
    is actually reachable "outside the shell" — both already carry the product's identity
    via the nav. No change needed.
  - **403** (`RequireRole`'s "You don't have access to this page" panel) renders inside
    whatever route it guards, all of which sit under `AppShell` — same reasoning as
    above: always shown with `TopBar` present. No change needed.
  - **Loading splash before the shell mounts**: none exists. `main.tsx` reads the stored
    auth session synchronously (`sessionStorage`) before the first render, and
    `AuthProvider`'s `isLoading` flag is scoped to an in-flight sign-in submission, not an
    initial app-boot state — there's no top-level splash/suspense screen in the router
    config to treat.
  - Conclusion: `/login` is the only genuine pre-shell, outside-the-shell screen in the
    app. It's the only screen this ticket needed to change.
- CI: `cd ui && npm run check` (tsc --noEmit, eslint --max-warnings 0, stylelint,
  prettier --check, vitest run) exits 0 — 28 test files / 144 tests passed, no new tests
  added (no behavior change worth a dedicated test; existing `TopBar.test.tsx` continues
  to pass unchanged against the refactored nav markup).
