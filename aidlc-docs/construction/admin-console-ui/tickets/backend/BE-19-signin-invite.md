---
id: BE-19
title: Sign-in invite — email a teammate to finish connection sign-in (BE-12 slice 3)
category: backend
severity: Low
source: BE-12's own scope, split out after Slice 1 closed (2026-12-24) — no token/email infra exists anywhere in this codebase
---

## Area

Connect wizard's `SignInInvite` — the wizard UI already calls a fixture `sendSignInInvite`
with nothing real behind it.

## Problem

Lets one operator hand off an in-progress connection (one that `ErpInstance.is_live` is
still false for — see BE-12's Slice 1 `is_live`/`needs_secret` logic) to a teammate to
finish signing in, via an emailed, time-limited link. Confirmed: **no token or email
infrastructure exists anywhere in this codebase today** — this is new infra, not a schema
gap like most of BE-12's other pieces.

## Why it matters

Low severity and low usage frequency relative to BE-12's other slices — flagged as the
right one to defer, not skip outright, since a real "someone else needs to finish OAuth
sign-in" case does come up in ERP onboarding.

## Recommended fix

- A time-limited, single-use token tied to one `ErpInstance` id, plus whatever this
  codebase's existing email-sending capability is (check BE-14's reseller email loop once
  built — may be the first real email-sending infra in this app, worth reusing rather than
  building a second one).
- An unauthenticated (token-only) endpoint that lets the invited teammate complete sign-in
  without a full operator login.

## Acceptance criteria

- [ ] An operator can email a teammate a link to complete sign-in on an in-progress
      connection; the teammate completes it without needing a full operator account.
- [ ] The link expires and is single-use.

## Related

- [BE-12](BE-12-connection-health-and-detail.md) — Slice 1, closed; this is Slice 3.
- [BE-14](BE-14-reseller-email-communication-loop.md) — check for reusable email-sending
  infra before building a second path.
