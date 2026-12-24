---
id: BE-10
title: "DECIDED: stay file/email-only (no reseller Order API) — remaining scope is the smaller, independent fixes"
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/resellers/types.ts vs src/api/graphql/operator/schema.py); decided 2026-12-24
status: Closed (commit e7fde76)
---

## Closed

Both remaining acceptance criteria pass: `ResellerType` exposes `status`/`contactEmail`
(the latter now unblocking BE-14), `WebhookEndpointType` exposes real health
(`failing`/`queued`/`lastResponse`) plus a `testWebhookEndpoint` connection test, and
`registerResellerWebhook` accepts and validates `event_types`, verified end-to-end against
a real dispatched order with a genuine control (a filtered endpoint received nothing, an
unfiltered one did). `ui/src/data/resellers/` — found still fixture-only — is now wired to
real GraphQL, same pattern as BE-09.

One real gap flagged, not fixed here: `Reseller.status` is a stored label only — nothing in
dispatch or order submission reads or enforces it (unlike `ErpInstance` pausing, which
really blocks delivery) — yet the UI's own copy ("Orders paused" badge, "Pause orders"
button) implies real enforcement. Tracked as [BE-23](BE-23-reseller-pause-not-enforced.md).

## Decision (2026-12-24)

**No reseller Order API, file-upload channel, or auto-create — stay file/email-only.**
BE-14's quote-out/PO-in(PDF+LLM)/status-out email loop is the one and only channel a
realistic, non-integrated reseller gets; there is no authenticated API caller, keeping
ADR-0008 ("resellers are reached only through outbound webhooks, never as authenticated
GraphQL callers") fully intact with no extension. This resolves this ticket's biggest,
most speculative piece (the "Order API" decision below) — **do not build the Order API
key-issuance, file-ingestion-channel, or auto-create-after-N-clean-orders pieces.**

**What's left, and still worth doing regardless of that decision** (flagged as such when
this ticket was first written): the smaller `ResellerType`/`registerResellerWebhook` gaps
below. [BE-14](BE-14-reseller-email-communication-loop.md) specifically needs
`contactEmail` to exist before it can send anything — this part is not optional filler,
it's a real dependency.

## Decision (2026-12-24, second): one ERP connection per subsidiary, by design

A subsidiary routes to exactly one ERP connection at a time — `set_erp_route` already
enforces this (an `erp_instance_id` can't be claimed by a second, different subsidiary).
Confirmed as the intended model, not an accidental constraint: supporting one ERP instance
shared by multiple subsidiaries would complicate the product for a need that doesn't exist
today. **This resolves the "customer-ID keying" mismatch below as moot, not pending** —
there is no "more than one subsidiary routes through it" case to handle, so
`BindingType`'s per-(reseller, erp_instance) keying is already correct for the model as
decided. Dropped from this ticket's acceptance criteria.

## Area

Resellers (`ui/src/data/resellers/types.ts`) vs. `ResellerType`/`register_reseller_webhook`
(`src/api/graphql/operator/schema.py:898-929`, `types.py:222-227`).

## Problem

`ResellerDetail.channels` (`resellers/types.ts:77-93`) models three separate ways a
reseller's orders can reach the platform: an **Order API** client with an issued key
(`{clientId, keyEnding}`), **file-based** PO upload (a named file format), and
**auto-create** (automatically place an order once a reseller has had N "clean" orders in
a row). `RegisterResellerInput.orderApi`/`.orderFiles` (`resellers/types.ts:111-112`) let
an operator turn these on when registering a reseller.

None of this exists on the backend. `ResellerType` is `tenant_id`, `name`,
`webhook_urls` only (`types.py:222-227`) — webhooks are *outbound* (platform to reseller),
the opposite direction from what `channels` describes, which is how orders get *in*.
There's no API-client/key-issuance concept for resellers anywhere in the schema (the only
API clients modeled are ERP instance credentials, a different thing), no file-upload
ingestion path, and no "auto-create after N clean orders" automation. Also missing on
`ResellerType`/`ResellerDetail`: a paused/active status, `contactEmail`, and per-endpoint
health detail (`EndpointState`'s `failing`/`queued`/`nextRetryAt`, and a connection test —
`WebhookEndpointType` has `is_active` but none of the live-health fields the UI wants).
One more, smaller gap in the same area: `registerResellerWebhook`'s signature has no
`event_types` parameter at all (`schema.py:899-908`) — its body always calls the
underlying service with `event_types=None` (every event). `ResellerDetail.updateTypes`
(`resellers/types.ts:91`) expects this to be settable per reseller; the service layer
already accepts it, but the mutation itself needs the argument added before anything can
pass it through.

One more structural mismatch worth flagging here (a customer-ID keying question that used
to live here is now decided — see the one-ERP-per-subsidiary decision below):
- **Quote shape.** `issueQuote` requires `end_customer_name`, `ship_to`, `valid_from`, and
  a list of priced `lines` (`schema.py:1298-1308`). The UI's `QuoteInput`
  (`resellers/types.ts:95-102`) has none of those — just `resellerId`, `subsidiaryId`, a
  single `product`/`unitPrice`/`currency`, and `validUntil`. These don't already match;
  the UI's single-product quote model is a strict subset of what the mutation needs.

## Why it matters

This is this ticket's biggest piece, and it isn't a simple mismatch — it conflicts with a
documented architectural decision. The README states plainly: *"Resellers are reached only
through outbound webhooks, never as authenticated GraphQL callers (ADR-0008)"* — and that
holds in code today: `src/api/app.py` registers exactly one GraphQL route,
`/graphql/operator`; there is no `/graphql/reseller` (the README's own "run locally" URL
table lists one, but nothing serves it). `submitOrder` also requires the `ORDER_OPS` role
(`schema.py:1366`), so a reseller's own integration cannot call it directly — only an
operator, acting on the reseller's behalf, can today. An inbound "Order API" that lets a
reseller authenticate and submit directly is the opposite of ADR-0008's decision, not an
extension of it.

## Recommended fix — remaining scope only (Order API/file-channel/auto-create are out)

- Add `status` and `contactEmail` to `ResellerType`/`ResellerDetail` — `contactEmail` is a
  real BE-14 dependency, not speculative.
- Surface per-endpoint health (`EndpointState`'s `failing`/`queued`/`nextRetryAt`) instead
  of just `is_active`, plus a connection test.
- Add an `event_types` argument to `registerResellerWebhook` so a reseller's chosen update
  types are passed through instead of the mutation always sending `None`.
- Binding/customer-ID keying: decided above — no change needed, `BindingType` is already
  correct for the one-connection-per-subsidiary model.
- The quote shape mismatch (`QuoteInput` vs. `issueQuote`'s real multi-line/end-customer/
  ship-to shape) is a frontend-side scoping question once BE-14's UI exists, not a backend
  gap — `issueQuote` already supports the fuller range; the UI model just doesn't use it.

## Acceptance criteria

- [x] Order API / file-upload channel / auto-create: decided — not building these.
- [x] `ResellerType` exposes status and contact email; webhook endpoints expose health
      detail beyond `is_active`.
- [x] `registerResellerWebhook` accepts an `event_types` argument, and a reseller's chosen
      update types are passed to it instead of always defaulting to every event.
- [x] Binding/customer-ID keying: decided — moot under the one-connection-per-subsidiary
      model, no change needed.
