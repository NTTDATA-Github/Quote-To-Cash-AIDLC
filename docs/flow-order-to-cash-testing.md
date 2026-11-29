# Order-to-Cash Integration: Testing Guide

**System:** ERP Integration & Mapping Platform
**Last Updated:** 2026-11-30

## What this system actually is

This is an **ERP integration/mapping platform**, not a reseller order-submission
portal. There is no `createOrder` mutation and no reseller-facing API — only
`src/api/graphql/operator` is mounted (see `src/api/app.py`). Orders are tracked once
they exist in the connected ERP; this platform ingests their status changes, maps them
to a canonical schema, and surfaces failures (dead letters) and data conflicts for an
operator to resolve.

An earlier version of this document described a reseller order-submission flow
(`createOrder`, outbound webhook self-registration via a `/graphql/reseller` endpoint)
that was never implemented. That content has been removed — everything below is
verified against the real schema and real staging infrastructure.

## The real flow

```
Operator (via operator GraphQL)
  1. registerConnection   — register an ERP (NetSuite/Odoo), with its credentials
  2. createSubsidiary     — a fulfillment entity
  3. setErpRoute          — point the subsidiary at the ERP connection
  4. createBinding        — bind a reseller/tenant to that connection
  5. verifyBinding        — mark the binding usable
  6. registerResellerWebhook — notification channel for that reseller (optional)

ERP (NetSuite/Odoo) — order origination happens here, not in this platform
  └─→ Order created in the ERP directly

This platform — order tracking (status sync only, not creation)
  ├─→ ReconcileSweeper (RECONCILE_INTERVAL_SECONDS) — polls the ERP, applies any
  │     status transition for orders it already knows about
  └─→ POST /erp/webhook/{connection_id}[/{webhook_secret}] — inbound ERP push,
        same "already known" constraint (InboundWebhookService.handle, ingress.py)

Operator visibility & remediation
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
