---
id: FE-19
title: Wire the revamped UI to the real backend (GraphQL client, sign-in, role guards)
category: frontend
severity: High
source: schema-gap-analysis
status: Closed (commit 852a1b3)
---

# Wire the revamped UI to the real backend

**Related**: every BE-0x ticket — this is what actually calls them once they exist.

## Problem

The revamped `ui/` (`revamp/admin-console` branch) talks to nothing but its own in-memory
fixtures (`ui/src/data/*/api.ts`) — confirmed: no file under `ui/src` references
`VITE_GRAPHQL_URL`, `VITE_DATA_SOURCE`, or `VITE_KEYCLOAK_*`, and `ui/src/data/client.ts`
is pure `setTimeout`-backed mock plumbing with no `fetch`/GraphQL call of any kind.

This isn't starting from zero: `main`'s `ui/` (before this revamp replaced it — 277 files
changed, `api/`/`auth/` folders dropped) already had a real GraphQL client and Keycloak
sign-in wired up and working against this same backend, per `README.md`: *"`ui` (React
SPA): AdminOps. Talks to `api` over GraphQL only."* `scripts/local.sh up` still boots the
whole connected stack (api, Keycloak, Odoo, the old AdminOps) today.

Double-check, don't assume, how the old client resolved the URL: `main:ui/src/api/client.ts`
builds the request as `` `${VITE_GRAPHQL_URL}/${audience}` `` with `audience = "operator"` —
so `ui/.env`'s current `VITE_GRAPHQL_URL=http://.../graphql` is actually correct for that
client's expectation (it appends `/operator` itself to reach `src/api/app.py`'s one
registered route). Don't "fix" this value when porting the client over; only change it if
the ported client's own URL-building logic differs from the original.

## Why it matters

Every backend ticket in this folder (BE-01 through BE-12) is pointless to build if nothing
in `ui/` ever calls it. This is the one piece of work that turns "the schema has what we
need" into "the screen shows real data."

## Recommended fix

- Port `main`'s `ui/src/api/` (`client.ts` + `queries/{admin,events,mapping,orders}.ts`)
  and `ui/src/auth/` (`AuthContext.tsx`, `keycloakAuth.ts`) into this revamp's structure —
  they're a known-working starting point, not a rewrite.
- Implement the `VITE_DATA_SOURCE` switch `.env.example` already documents
  ("fixtures... queries move to the operator GraphQL API as each backend lands") so each
  domain's `api.ts` can move off fixtures independently, screen by screen, as its BE-0x
  ticket lands — rather than one all-at-once cutover.
- Reintroduce role-guarded routing (ADMIN / INTEGRATION / ORDER_OPS) matching
  `require_role` on the mutations/queries each screen calls.

## Acceptance criteria

- [ ] Signing in with a real Keycloak account (e.g. `operator1`/`operator1` per
      `README.md`) reaches the app.
- [ ] At least one domain (recommend: Orders, once BE-07 lands) can be switched from
      fixtures to the real API via `VITE_DATA_SOURCE` with no other code change.
- [ ] A route gated to a role the signed-in user doesn't have is refused, matching the
      backend's own `require_role` check (not just hidden in the nav).
- [ ] The ported client reaches `src/api/app.py`'s `/graphql/operator` route in practice
      (verify against the running `scripts/local.sh` stack, not just by reading `.env`).

## Closed

Commit `852a1b3`. Ported `main`'s GraphQL client, Keycloak auth, and the `VITE_DATA_SOURCE`
switch; added role-gated routing (`RequireRole`) and a login page; wired the Orders domain
over as the first proof the switch works end to end. Verified against the running stack:
real sign-in, real order data from `/graphql/operator`, and a role-gated route refused the
same way the backend's own `require_role` check does. Every BE-0x ticket closed since has
wired its own domain's `ui/src/data/*/api.ts` the same way, reusing this plumbing rather
than redoing it.
