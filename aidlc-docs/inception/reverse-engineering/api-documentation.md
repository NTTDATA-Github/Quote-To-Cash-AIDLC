# API Documentation

## REST APIs

### Operator GraphQL
- **Method:** POST
- **Path:** `/graphql/operator`
- **Purpose:** the only application API. Used by the operator UI. Roles from the JWT: ADMIN (superset), INTEGRATION, ORDER_OPS (`src/api/graphql/context.py`).

### ERP webhook
- **Method:** POST
- **Path:** `/erp/webhook/{erp_instance_id}` and `/erp/webhook/{erp_instance_id}/{webhook_secret}`
- **Purpose:** inbound ERP status events into the event inbox.

### Health
- **Method:** GET
- **Path:** `/livez`, `/readyz`, `/metrics`

There is no reseller-facing API. Resellers do not authenticate to the portal; they receive outbound webhooks only. ADR-0008 planned a reseller GraphQL schema that was never built.

## Internal APIs

### Operator GraphQL queries (from `schema.py`)
orders, order detail and events, notifications, webhook endpoints, order conflicts, conflict detail and explanation, severity rules, dead letters, dead-letter clusters and AI clusters, dead-letter history, health points, ERP instances, bindings, resellers, subsidiaries, ERP route, quotes, canonical schemas, mapping jobs, ERP types, users.

### Operator GraphQL mutations
- **ERP onboarding:** `register_erp_instance`, `update_erp_instance`, `pause_erp_instance`, `resume_erp_instance`, `rename_erp_instance`, `test_erp_endpoint`, `create_binding` (and binding updates), `create_subsidiary`, `rename_subsidiary`, `set_erp_route`.
- **Mapping:** `register_canonical_schema`, `submit_mapping`, `probe_erp_samples`, `suggest_sample_requests`, `submit_mapping_from_probe`, approve and reject mapping jobs.
- **Orders:** `issue_quote`, `submit_order`, `set_vendor_date`.
- **Exceptions:** `set_conflict_severity_rule`, `resolve_conflict`, `assign_conflict`, `resend_dead_letters`, `purge_dead_letters`, `investigate_dead_letter_cluster`.
- **Resellers and webhooks:** `rename_reseller`, `register_reseller_webhook`, `pause_webhook_endpoint`, `resume_webhook_endpoint`.
- **Users:** `create_user` and role changes.

### ErpAdapter port (`integration/erp/application/ports.py`)
- **Methods:** `submit(target, payload) -> SubmissionResult`, `fetch_status(target, erp_order_id)`, `fetch_partner_orders(target, ...)`, `fetch_shipments(target, ...)`, `fetch_invoices(target, ...)`, `cancel(target, erp_order_id)`. Optional, found with `getattr`: `test_connection`, `fetch_order`.
- **Parameters:** `ErpTarget(erp_type, base_url, credentials, secret)`.
- **Return types:** `SubmissionResult(success, erp_order_id, error, terminal)`, shipment and invoice DTOs with stable ERP IDs.

## Data Models

### Order (event-sourced aggregate)
- **Fields:** order_id, tenant_id, subsidiary_id, client_reference, lines (product_key, quantity, unit price, tax, discount), parties, state, fulfilment, delivery and invoice status, erp_instance_id, erp_order_id.
- **Validation:** unique order reference per tenant (`DuplicateOrderReference`), state transition guard (`OrderInvalidTransition`).

### ErpInstance
- **Fields:** erp_instance_id, erp_type, label, base_url, credentials (non-secret dict), secret_ref, status, webhook_secret_ref, auth_type.
- **Relationships:** bindings, subsidiary routes.

### TenantErpInstanceBinding, Reseller
- **Fields:** binding_id, tenant_id, erp_instance_id, erp_customer_id, status (TO_VERIFY and others); reseller tenant_id, name.

### Subsidiary, SubsidiaryRoute (sales.quoting)
- **Fields:** subsidiary_id, name, country, language; route = subsidiary_id to (erp_instance_id, erp_company_id as one string).

### Quote, OrderConflict, MappingProposal, DeadLetter, WebhookEndpoint
- Quote: subsidiary, reseller, lines, validity, status.
- OrderConflict: reason, severity, SLA, category and source, attempts, assigned_to, resolution, conflicting_fields.

### Migrations
0001 target architecture, 0002 order lines, 0003 webhook secret ref, 0004 webhook outbound, 0005 item price, 0006 connection credentials, 0007 item tax discount, 0008 quotes parties kind, 0009 order number unique, 0010 erp routing drop catalog, 0011 erp event inbox, 0012 drop audit log, 0013 subsidiary erp company, 0014 one odoo one subsidiary, 0015 mapping proposer, 0016 resellers, 0017 connections before adapters, 0018 webhook endpoint auth, 0019 active binding uniqueness, 0020 order conflicts, 0021 conflict severity rules, 0022 conflict category columns, 0023 dead letter actions, 0024 drop conflict assigned_to, 0025 conflict resolved_by, 0026 conflict source, 0027 conflict fields, 0028 conflict reassign, 0029 connection to instance.
