# System Architecture

## System Overview

A Python 3.11 modular monolith (ADR-0001) with two processes built from the same code: the API (FastAPI + Strawberry GraphQL) and the worker (outbox relay, Service Bus consumers, reconcile scheduler, ADR-0010). Postgres is the single shared database (ADR-0004). The operator UI is a React 18 + Vite single-page app. Deployment targets Azure Container Apps through Terraform. An older AWS Odoo POC remains in `infra/aws-odoo-poc/`. A separate service, `erp-agent-service`, generates adapter code. A configuration-engine POC lives in `poc/`.

## Architecture Diagram

```mermaid
flowchart TB
    UI["ui/ React operator console"]
    KC["Keycloak or Entra ID"]
    API["API process: FastAPI, GraphQL /graphql/operator, /erp/webhook, health"]
    WK["Worker process: outbox relay, consumers, reconcile scheduler"]
    PG[("Postgres: event store, read models, reference data")]
    SB[["Azure Service Bus"]]
    KV[("Azure Key Vault")]
    ERP["ERPs: Odoo, NetSuite"]
    AG["erp-agent-service"]
    LLM["LLM providers"]
    MCP["MCP ERP server (scripts/mcp_erp.py)"]
    UI --> API
    UI --> KC
    API --> KC
    API --> PG
    API --> SB
    WK --> PG
    WK --> SB
    WK --> ERP
    API --> KV
    WK --> KV
    ERP --> API
    API --> AG
    API --> LLM
    MCP --> ERP
```

Text alternative: the UI calls the API and signs in through Keycloak or Entra. API and worker share Postgres and Service Bus and read secrets from Key Vault. Only the worker calls ERPs for delivery and reconcile. ERPs post webhooks to the API. The API calls erp-agent-service and LLM providers. The MCP server uses the adapters directly.

## Component Descriptions

### src/api (2,361 lines)
- **Purpose:** HTTP edge. `app.py` mounts the operator GraphQL router, webhooks and health.
- **Dependencies:** `src/composition.py`, every module's application services.
- **Type:** Application.

### src/composition.py (1,406 lines)
- **Purpose:** composition root. Builds memory or Postgres repositories by `APP_PROFILE`, the adapter registry, resolvers, LLM clients, and the `Container`.
- **Type:** Application wiring.

### src/worker (388 lines)
- **Purpose:** worker entrypoint, Service Bus consumers, outbox relay, instance lock, reconcile scheduler.

### src/modules (about 18,500 lines incl. tests)
- **integration:** erp 3,106, mapping 2,122, conflicts 1,713, deadletters 1,660, webhooks_outbound 1,108, webhooks_inbound 596.
- **sales:** ordering 3,354, quoting 900, shipment 302, invoicing 255.
- **reference:** erp_instances 940, tenancy 625.
- Each module has `domain`, `application`, `infrastructure` (memory and Postgres) and `tests`.

### src/shared (about 5,300 lines)
- config, eventsourcing, messaging, identity, secrets, llm, erp_auth, erp_probe, net, persistence, monitoring, types.

## Data Flow

```mermaid
sequenceDiagram
    participant Op as Operator UI
    participant API as API
    participant ES as Event store and outbox
    participant SB as Service Bus
    participant W as Worker
    participant A as ErpAdapter
    participant E as ERP
    participant R as Reseller endpoint
    Op->>API: submitOrder (GraphQL)
    API->>ES: OrderSubmitted, OrderValidated, OrderReadyForDelivery
    ES->>SB: relay outbox
    SB->>W: OrderReadyForDelivery
    W->>A: submit(target, payload)
    A->>E: ERP-specific request
    E-->>A: ERP order id or error
    W->>ES: OrderSentToErp or OrderRetrying or OrderRejected
    W->>A: fetch_status (reconcile sweep)
    A->>E: read status
    W->>ES: OrderConfirmed or OrderClosed
    ES->>SB: relay
    SB->>W: status event
    W->>R: signed webhook
```

## Integration Points

- **External APIs:** Odoo JSON-RPC, NetSuite REST with OAuth1 HMAC-SHA256, SAP OData (read-only, MCP only), reseller webhook endpoints, LLM providers, erp-agent-service HTTP API.
- **Databases:** Postgres (alembic 0001 to 0029).
- **Third-party services:** Azure Service Bus, Azure Key Vault, Azure Monitor, Keycloak or Entra ID, GitHub (through erp-agent-service).

## Infrastructure Components

- **Terraform (Azure):** `infra/azure/modules/` agent, compute, database, foundry, iam, identity, keycloak, messaging, mocks, observability, odoo, registry, secrets, ui; one `envs` folder and a `bootstrap`.
- **Terraform (AWS):** `infra/aws-odoo-poc/`, an older single-VM Odoo POC (ADR-0020 superseded by ADR-0023).
- **Deployment model:** Docker images (api, worker, agent, mcp, mocks, odoo, keycloak) pushed to ACR and run on Azure Container Apps. GitHub Actions: backend, ui, infra-azure, support-images.
- **Local:** `docker-compose.yml` with Postgres, Keycloak, Odoo, mocks.
