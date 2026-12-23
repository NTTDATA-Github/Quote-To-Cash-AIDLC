---
id: BE-10
title: Reseller "order channels" (API client, file upload, auto-create) don't exist on the backend
category: backend
severity: Medium
source: schema-gap-analysis (ui/src/data/resellers/types.ts vs src/api/graphql/operator/schema.py)
---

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

Two more structural mismatches worth flagging here:
- **Customer-ID keying.** `BuysFrom.erpCustomerId` (`resellers/types.ts:28-35`) is keyed
  per (reseller, **subsidiary**). `BindingType` (`types.py:214-219`) is keyed per
  (tenant/reseller, **erp_instance**), with no `subsidiary_id` at all. If two subsidiaries
  ever route through the same ERP instance, there's no field on `BindingType` to say which
  subsidiary a given `erp_customer_id` belongs to — the UI's per-subsidiary model and the
  backend's per-instance model aren't the same shape.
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

## Recommended fix

- Confirm this is in scope before building it, and if so, treat it as an explicit decision
  to add to or override ADR-0008, not a routine schema addition — it's the biggest
  net-new surface in this whole gap analysis, and may be a deliberate "later" item.
- If it's needed, an inbound Order API almost certainly should **not** be GraphQL (keeping
  ADR-0008's "never an authenticated GraphQL caller" intact): a narrow, API-key-authenticated
  HTTP endpoint that resellers call directly, separate from `/graphql/operator`, landing in
  the same order-intake path `submitOrder` already uses once past auth.
- File-based PO ingestion needs a defined file format and a parser/validator, plus
  somewhere to land rejected rows for operator review.
- "Auto-create after N clean orders" is a policy flag plus a worker-side rule, not a
  synchronous mutation — fits the existing worker's reconciliation-sweeper pattern.
- Separately from the above (and worth doing regardless of the Order API decision): add
  `status`/`contactEmail` to `ResellerType`, surface per-endpoint health instead of just
  `is_active`, add an `event_types` argument to `registerResellerWebhook` so a reseller's
  chosen update types can be passed through instead of always sending `None`, and either
  add `subsidiary_id` to `BindingType` or otherwise resolve how one ERP instance serves
  customer IDs for more than one subsidiary. The quote shape mismatch is really a
  frontend-side scoping question for FE work once this ticket's channels decision is made,
  not a backend gap by itself — `issueQuote` already supports multi-line, end-customer,
  ship-to quotes; the UI model just doesn't use that range yet.

## Acceptance criteria

- [ ] Scope decision recorded for the Order API channel: build now (with an ADR update),
      or defer.
- [ ] If building: a reseller can be issued an Order API key via a non-GraphQL endpoint,
      shown to the operator once (same "shown once" pattern the webhook signing secret
      already uses).
- [ ] If building: an uploaded PO file in the agreed format creates an order the same way
      `submitOrder` does today.
- [ ] If building: the auto-create threshold is configurable per reseller and enforced by
      the worker, not the operator console itself.
- [ ] `ResellerType` exposes status and contact email; webhook endpoints expose health
      detail beyond `is_active`.
- [ ] `registerResellerWebhook` accepts an `event_types` argument, and a reseller's chosen
      update types are passed to it instead of always defaulting to every event.
- [ ] Binding/customer-ID keying is resolved so one ERP instance can serve correct
      per-subsidiary customer IDs when more than one subsidiary routes through it.
