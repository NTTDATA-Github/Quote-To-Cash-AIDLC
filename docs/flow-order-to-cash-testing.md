# Order-to-Cash Integration: Testing Guide

**System:** ERP Integration & Mapping Platform
**Last Updated:** 2026-12-04

## What this system actually is

This is an **ERP integration/mapping platform** run by a distributor's own back-office
staff (three roles: Admin, Integration, Order Ops — `src/api/graphql/context.py`), not a
reseller self-service portal. There is still no reseller-facing API — only
`src/api/graphql/operator` is mounted (see `src/api/app.py`) — but as of the
quote-to-order flow (FR-B1/FR-B2) a back-office user *can* create a new order, on a
reseller's behalf, against an issued quote. Orders that already exist in the ERP are
also tracked independently: this platform ingests their status changes, maps them to a
canonical schema, and surfaces failures (dead letters) and data conflicts for Order Ops
to resolve.

An earlier version of this document described a reseller **self-service** order flow
(`createOrder`, outbound webhook self-registration via a `/graphql/reseller` endpoint)
that was never implemented and still isn't — that remains out of scope (ADR-0008). The
quote-to-order flow below is operator-mediated, not reseller self-service.

## The real flow

```
Integration role (via operator GraphQL)
  1. registerConnection   — register an ERP (NetSuite/Odoo), with its credentials
  2. createSubsidiary     — a fulfillment entity
  3. setErpRoute          — point the subsidiary at the ERP connection
  4. createBinding        — bind a reseller/tenant to that connection
  5. verifyBinding        — mark the binding usable
  6. registerResellerWebhook — notification channel for that reseller (optional)

Order Ops role (via operator GraphQL) — creating a new order (FR-B1/FR-B2)
  7. issueQuote  — a priced, time-boxed quote for a reseller/subsidiary
  8. submitOrder — places an order against that quote, on the reseller's behalf;
       starts the real lifecycle and pushes to the subsidiary's routed ERP connection

ERP (NetSuite/Odoo) — orders can also originate here directly, outside this platform
  └─→ Order created in the ERP directly (no submitOrder call)

This platform — tracking any order it knows about (its own submitOrder calls, or one
adopted from the ERP)
  ├─→ ReconcileSweeper (RECONCILE_INTERVAL_SECONDS) — polls the ERP, applies any
  │     status transition for orders it already knows about
  └─→ POST /erp/webhook/{connection_id}[/{webhook_secret}] — inbound ERP push,
        same "already known" constraint (InboundWebhookService.handle, ingress.py)

Back-office visibility & remediation
  ├─→ query { orders { orderId status } }
  ├─→ query { deadLetters { id source eventId } } — failed event processing,
  │     backed by the real Azure Service Bus dead-letter sub-queue
  ├─→ mutation { resendDeadLetters(ids: [...]) } / purgeDeadLetters(ids: [...])
  ├─→ query { orderConflicts { conflictId status } } — data conflicts needing a call
  └─→ mutation { resolveConflict(conflictId: ..., resolution: ..., note: ...) }
```

## Step-by-step (verified against real staging)

### 1. Get an operator token

```bash
curl -X POST https://o2c-staging-keycloak.../realms/o2c/protocol/openid-connect/token \
  -d 'client_id=o2c-portal&username=operator1&password=<password>&grant_type=password'
```

### 2. Run the onboarding flow

```bash
bash scripts/test_erp_flow.sh <bearer_token>
```

Registers a NetSuite connection (pointed at the staging mock), creates a subsidiary,
routes it to that connection, creates and verifies a reseller binding, and registers a
reseller webhook. All five steps are checked for a real response, not just a 200.

### 3. Get an order tracked

There is currently no API to create an order directly in this platform. To test status
sync, an order must exist in the connected ERP first:

- **Odoo**: `scripts/seed_demo.py` creates a confirmed `sale.order` directly via Odoo's
  XML-RPC API.
- **NetSuite (mock)**: `POST /services/rest/record/v1/salesOrder` on the mock
  (`scripts/mock_netsuite.py`).

Once an order exists in the ERP, the reconcile sweeper (or an inbound webhook) picks it
up on its next pass — it does not create a new tracked order on its own; `discover` (if
configured) only adds already-existing ERP order ids to the sweep.

### 4. Check it landed

```graphql
query { orders { orderId status } }
```

### 5. Simulate an ERP status push directly

```bash
curl -X POST https://o2c-staging-api.../erp/webhook/<connection_id> \
  -H "x-erp-signature: <HMAC-SHA256 over the raw body, using the connection's webhook secret>" \
  -d '{"eventType": "shipment.created", "orderId": "<erp_order_id>", ...}'
```

Outcomes: `ACCEPTED` (status transitioned), `NO_TRANSITION` (attributed, no mapped
status), `UNATTRIBUTABLE` (order not yet tracked — not an error), `UNAUTHORIZED` (bad
signature), `DUPLICATE` (already processed this delivery).

### 6. Dead letters and conflicts

These are independent of order origination — they're populated by real event
processing failures (dead letters, via the real Service Bus DLQ) and data conflicts
flagged during mapping, not by any specific test step:

```graphql
query { deadLetters { id source eventId } }
query { orderConflicts { conflictId status } }
query { integrationHealth { timestamp errorCount totalCount } integrationHealthSource }
```

## Support & Monitoring

**API Health:** `https://o2c-staging-api.../livez` (process up), `/readyz` (DB
connectivity — the real check; `/livez` does not touch the database)
**Swagger UI:** `https://o2c-staging-api.../docs`
