# Code Structure

## Build System
- **Type:** pip with locked requirements (`requirements.lock`, `requirements-dev.lock`, `requirements-mcp.txt`), npm for `ui/`.
- **Configuration:** `pyproject.toml` (ruff, import-linter contracts at lines 91-127, mypy), `pytest.ini`, `alembic.ini`, `.githooks/pre-commit`.

## Key Modules

```mermaid
flowchart LR
    api["src/api"] --> comp["src/composition.py"]
    worker["src/worker"] --> comp
    comp --> sales["sales: ordering, quoting, shipment, invoicing"]
    comp --> integ["integration: erp, mapping, conflicts, deadletters, webhooks"]
    comp --> ref["reference: erp_instances, tenancy"]
    integ --> ref
    sales --> shared["src/shared"]
    integ --> shared
    ref --> shared
```

Text alternative: api and worker depend on the composition root, which wires the three module groups. integration may depend on reference, never the other way. All modules depend on shared.

### Existing Files Inventory (ERP integration, the area most affected by the revamp)
- `src/modules/integration/erp/application/ports.py` (132) - `ErpAdapter` protocol, `ErpTarget`, `SubmissionResult`, shipment and invoice DTOs.
- `src/modules/integration/erp/application/delivery.py` (107) - `DeliveryHandler`: resolves adapter, submits, records result.
- `src/modules/integration/erp/application/reconcile.py` (91) - `ReconcileSweeper`: polls status per instance.
- `src/modules/integration/erp/domain/status_mapping.py` (79) - `STATUS_MAPPERS` per ERP type in code.
- `src/modules/integration/erp/infrastructure/odoo_adapter.py` (539) - Odoo JSON-RPC adapter.
- `src/modules/integration/erp/infrastructure/netsuite_adapter.py` (629) - NetSuite REST, OAuth1.
- `src/modules/integration/erp/infrastructure/sap_adapter.py` (230) - read-only OData, used only by the MCP server and one integration test.
- `src/modules/integration/erp/infrastructure/stub_adapter.py` (48), `demo_adapter.py` (53) - test and demo adapters.
- `src/modules/integration/erp/infrastructure/registry.py` (39) - `build_adapter_registry` returns ODOO and NETSUITE.
- `src/modules/integration/mapping/application/service.py` (325) - proposal states, approval launches code generation.
- `src/modules/integration/mapping/infrastructure/agent_launcher.py` (54) - HTTP call to erp-agent-service.
- `src/modules/integration/mapping/infrastructure/llm_proposer.py`, `request_suggester.py` - LLM mapping and sample request suggestions.
- `src/modules/reference/erp_instances/domain/erp_catalog.py` - `ERP_CATALOG` hardcoded dict.
- `src/shared/erp_auth/` (174) - NONE, API_KEY_HEADER, BASIC, BEARER_TOKEN request signing.
- `src/shared/erp_probe/` (392) - generic HTTP probe for sample requests.
- `src/shared/net/ssrf_guard.py` - outbound URL guard.
- `src/api/graphql/operator/schema.py` (1,629), `types.py` (476) - the whole operator API in two files.
- `src/composition.py` (1,406) - all wiring, including `_resolve_adapter_for`, `ErpInstancesResolver`.

## Design Patterns

### Ports and adapters
- **Location:** every module (`application/ports.py`, `infrastructure/`).
- **Purpose:** keep domain framework-free; swap memory and Postgres.
- **Implementation:** `typing.Protocol` ports, `APP_PROFILE=memory|postgres` selects implementations.

### Event sourcing (orders only)
- **Location:** `src/shared/eventsourcing`, `sales/ordering`.
- **Purpose:** full order history (ADR-0002).
- **Implementation:** aggregate with `apply_*`, event store, projections to read models.

### Transactional outbox and inbox
- **Location:** `src/shared/messaging`, `webhooks_inbound`.
- **Purpose:** reliable async delivery and idempotent webhook intake (ADR-0007).

### Adapter registry
- **Location:** `integration/erp/infrastructure/registry.py`.
- **Purpose:** one code adapter per ERP type (ADR-0003). This is the pattern the revamp replaces.

## Critical Dependencies
- **fastapi 0.115.0**, **strawberry-graphql** - API.
- **sqlalchemy / psycopg**, **alembic 1.13.3** - persistence and migrations.
- **httpx 0.27.2** - ERP and webhook HTTP.
- **azure-servicebus 7.12.3**, **azure-keyvault-secrets 4.9.0**, **azure-identity 1.19.0**, **azure-monitor-query 2.0.0** - Azure.
- **pydantic** - config and DTOs.
- **hypothesis** - property tests.
- UI: **react 18.3**, **react-router-dom 6.26**, **@tanstack/react-query 5.59**, **vite 5.4**, **typescript 5.6**.
