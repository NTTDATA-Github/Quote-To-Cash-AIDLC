---
id: BE-19
title: Sign-in invite — email a teammate to finish connection sign-in (BE-12 slice 3)
category: backend
severity: Low
source: BE-12's own scope, split out after Slice 1 closed (2026-12-24) — no token/email infra exists anywhere in this codebase
status: Closed (commit bb86b8a)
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

## Resolution (2026-12-24)

Both acceptance criteria met. Confirmed BE-14's `EmailSender` (`src/shared/email/client.py`)
is reused as-is — no second email path built. Confirmed there is no existing "issue our
own short-lived token" pattern anywhere in this codebase to mirror: PyJWT here only
*verifies* tokens an external IdP (Keycloak/Entra) already signed (`shared/identity/`),
it never issues one. Single-use needs server-side state regardless of whether the token
itself is a JWT, so a stateless-JWT-plus-a-revocation-list would have been two mechanisms
doing one job — built a plain opaque token instead (`secrets.token_urlsafe(32)`), with
only its SHA-256 hash ever stored (`hashlib.sha256` + `hmac.compare_digest`, the same
constant-time discipline the inbound-webhook signature checks already use). Time-limited
and single-use are then both just columns on one small row, no second mechanism needed.

**New `reference.signin_invites` leaf subdomain** (domain/application/infrastructure,
same shape as `reference.approvals`): `SignInInviteService.invite(erp_instance_id, email,
invited_by)` refuses a connection that's already live (BE-12's own `is_live` — nothing
to hand off) and otherwise emails a link good for 72 hours (matching the Connect wizard's
own fixture, `ui/src/data/connections/api.ts`'s `sendSignInInvite`) to
`{PUBLIC_BASE_URL}/sign-in-invites/{invite_id}/{token}`. `.redeem(invite_id, token,
secret)` verifies the token, checks it's neither expired nor already used, then calls a
new, narrower `ErpInstanceService.complete_sign_in` (sets just the secret — not the whole
label/base_url/credentials `update()` form a redeeming teammate has no reason to retype)
and marks the invite used. `.peek(...)` is the same validation without the mutation, for
a side-effect-free page load.

**The unauthenticated endpoint**: a new `src/api/http/signin_invites.py` FastAPI router,
mounted in `app.py` alongside the existing inbound-webhook routes — deliberately *not*
under `/graphql/operator`, whose own `_build_context` rejects every request without a
valid operator bearer token before GraphQL execution even starts (confirmed by reading
it: there was no way to add an "unauthenticated mutation" to that schema at all). `GET
/sign-in-invites/{invite_id}/{token}` renders a minimal, self-contained HTML form (one
field: the connection's password or API key — the one thing a redeemer actually
supplies); `POST` the same path completes it. No SPA/React involved, so this stays
entirely backend-owned.

**Operator side**: a new authenticated mutation, `sendSignInInvite(erpInstanceId,
email)`, same role (`INTEGRATION`) and style as the other connection-admin mutations
(`setRequestLimit`, `renameErpInstance`) — returns `{email, expiresAt}`, matching the
wizard fixture's own `SignInInvite` shape.

**New setting**: `PUBLIC_BASE_URL` (default `http://localhost:8000`) — this backend's own
externally-reachable origin, needed to build a clickable link; nothing like it existed
before (BE-14's status-out emails are plain text with no link at all).

**Deliberately left out of scope — frontend wiring**: the Connect wizard's own
`sendSignInInvite(draftId, email)` fixture is scoped to a client-only `ConnectionDraft`,
*before* a connection is ever registered as a real `ErpInstance` — there is no backend
equivalent of a wizard draft (confirmed by BE-20's own investigation:
`ui/src/data/connections/api.ts` is 100% fixture-backed, no GraphQL variant exists at
all, and wiring the whole Connections/wizard UI is BE-12's own explicitly deferred
"separate frontend ticket regardless"). This ticket's own problem statement frames the
invite as tied to "one `ErpInstance` id", not a draft — so what got built here targets an
already-registered, not-yet-live connection (the Connection Detail page's own
`SignInInvite` use case), matching the ticket text over the wizard fixture's draft-first
shape. Wiring either the wizard or a Connection Detail "invite a teammate" button to this
real mutation is, consistently with BE-20's own precedent, that same deferred frontend
ticket's job, not this one's.

**Verified**: `pytest src tests -q` clean (822 passed / 4 skipped — 15 new tests: 7 in
`signin_invites/tests/test_service.py`, 3 in `erp_instances/tests/test_instances.py`, 5
HTTP/GraphQL integration tests in `tests/integration/test_signin_invites.py`), `ruff
check`, `mypy` (no new errors — checked line-by-line against the pre-change files; the
one new-file mypy complaint, `Row` needing a type parameter in the Postgres repository,
matches `approvals/infrastructure/postgres.py`'s own identical, already-accepted
pattern), `lint-imports` (4 kept, 0 broken, `reference.signin_invites` importing
`reference.erp_instances` directly — no contract forbids one `reference` leaf subdomain
depending on another, only `reference` depending on `sales`/`integration`) all clean.
`migrations/versions/0036_signin_invites.py` chains cleanly to a single head
(`alembic heads` → `0036_signin_invites`); not applied to this session's shared Postgres
for the same reason BE-20 didn't — a concurrent sibling worktree session was migrating
it to an unrelated revision.
