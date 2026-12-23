# Business Overview

## Business Context Diagram

```mermaid
flowchart LR
    Reseller["Reseller (buyer)"]
    Operator["Operator (back office: ADMIN, INTEGRATION, ORDER_OPS)"]
    Portal["Order-to-Cash portal (o2c)"]
    ERP["Subsidiary ERPs (Odoo, NetSuite, SAP read-only)"]
    LLM["LLM providers (Anthropic, OpenAI, Bedrock, Azure Foundry)"]
    Agent["erp-agent-service (adapter code generation)"]
    Reseller -- "webhook updates (outbound)" --> Reseller
    Portal -- "signed status webhooks" --> Reseller
    Operator -- "GraphQL operator API" --> Portal
    Portal -- "submit, status, shipments, invoices" --> ERP
    ERP -- "inbound webhooks" --> Portal
    Portal -- "classify and explain conflicts" --> LLM
    Portal -- "approved mapping launches a run" --> Agent
```

Text alternative: operators use the portal through a GraphQL API. The portal sends orders to each subsidiary's ERP, reads status, shipments and invoices back, and pushes signed status updates to resellers' webhook endpoints. LLMs classify conflicts and suggest mappings. An approved mapping triggers erp-agent-service to generate adapter code as a pull request.

## Business Description

- **Business description:** a group of subsidiaries sells to resellers. Each subsidiary runs its own ERP. The portal takes reseller orders priced from quotes, routes each to the right subsidiary's ERP, keeps the canonical order lifecycle in step with the ERP, and tells resellers what happened.
- **Business transactions:**
  - **Issue quote:** an operator issues a quote for a reseller at a subsidiary. Routing to an ERP instance is decided at quote time (ADR-0019).
  - **Submit order:** an order is created from a quote through the operator GraphQL `submit_order` mutation. There is no reseller-facing order API today.
  - **Observe ERP order (pull):** orders created directly in the ERP are pulled (`fetch_partner_orders`) and recorded as `OrderObserved`.
  - **Validate and deliver:** the order is validated, then delivered to the ERP by the worker through an `ErpAdapter`.
  - **Reconcile status:** a scheduler polls each ERP instance and maps native status to canonical status. Inbound ERP webhooks do the same in near real time.
  - **Shipments and invoices:** fetched from the ERP and applied as line-level fulfilment and invoicing (saga, ADR-0018).
  - **Notify reseller:** signed outbound webhooks per reseller endpoint, with pause and resume.
  - **Conflicts:** orders the ERP refused or that diverged are opened as conflicts with severity, SLA, category (rule or AI), assignment and resolution that can re-drive delivery (ADR-0027).
  - **Dead letters:** failed messages are listed, clustered (optionally by AI), resent or purged.
  - **ERP onboarding:** register an ERP instance (connection), bind resellers with their ERP customer IDs, route subsidiaries to an instance and ERP company, propose and approve a field mapping, which launches adapter code generation.
- **Business dictionary:**
  - **ERP instance (connection):** one real ERP system or account, with base URL, auth type and a secret reference.
  - **ERP type:** the kind of ERP (ODOO, NETSUITE, SAP). Today it is a code adapter plus a catalog entry.
  - **Subsidiary:** a company in the group. Routed to one ERP instance plus an ERP company ID.
  - **Reseller (tenant):** the buyer. Bound to ERP instances with an ERP customer ID.
  - **Canonical order:** the portal's own order model. States: SUBMITTED, VALIDATED, ACCEPTED, SENT_TO_ERP, CONFIRMED, CLOSED, REJECTED, RETRYING, CANCELLED, with separate fulfilment, delivery and invoice statuses.
  - **Conflict:** one order needing an operator decision.
  - **Mapping proposal:** a field mapping from canonical order to ERP fields, which today feeds code generation.

## Component Level Business Descriptions

### sales.ordering
- **Purpose:** the canonical order and its lifecycle (event sourced, ADR-0002).
- **Responsibilities:** submit, observe, validate, send, retry, confirm, fulfil, invoice, close, cancel. Read-model projections for the operator UI.

### sales.quoting
- **Purpose:** quotes, subsidiaries and subsidiary-to-ERP routing.
- **Responsibilities:** issue quotes, own the price used by orders (ADR-0016), keep `Subsidiary` and `SubsidiaryRoute`.

### sales.shipment, sales.invoicing
- **Purpose:** shipments and invoices read back from the ERP, applied to orders.

### integration.erp
- **Purpose:** talk to ERPs.
- **Responsibilities:** the `ErpAdapter` port, per-ERP adapters, adapter registry, native status mapping, delivery handler and reconcile sweeper.

### integration.mapping
- **Purpose:** field mapping proposals and approval.
- **Responsibilities:** canonical schema registry, LLM-proposed mappings, sample probing, approval that launches erp-agent-service code generation.

### integration.conflicts, integration.deadletters
- **Purpose:** operator exception handling.

### integration.webhooks_inbound, integration.webhooks_outbound
- **Purpose:** receive ERP webhooks (event inbox, ADR-0007), send signed reseller updates.

### reference.erp_instances, reference.tenancy
- **Purpose:** ERP instance registry and catalog; resellers and their ERP bindings.

### shared.*
- **Purpose:** cross-cutting: config, eventsourcing, messaging (outbox, Service Bus), identity (JWT), secrets (Key Vault), LLM clients, ERP auth, ERP probe, SSRF guard, persistence, monitoring.
