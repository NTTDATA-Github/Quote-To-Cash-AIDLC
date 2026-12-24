---
id: PL-05
title: Give the login page and other full-page states the product's own identity
category: Polish
severity: Medium
source: UI/UX polish-pass audit (2026-12-24), observed directly on /login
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
