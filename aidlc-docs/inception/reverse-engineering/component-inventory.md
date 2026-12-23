# Component Inventory

## Application Packages
- `src/api` - FastAPI app, operator GraphQL, ERP webhooks, health.
- `src/worker` - worker process: relay, consumers, reconcile scheduler.
- `src/composition.py` - composition root.
- `src/modules/sales/ordering` - order aggregate, projections.
- `src/modules/sales/quoting` - quotes, subsidiaries, routes.
- `src/modules/sales/shipment`, `src/modules/sales/invoicing` - shipments and invoices.
- `src/modules/integration/erp` - adapter port, adapters, delivery, reconcile.
- `src/modules/integration/mapping` - mapping proposals and code-generation launch.
- `src/modules/integration/conflicts` - conflicts.
- `src/modules/integration/deadletters` - dead letters.
- `src/modules/integration/webhooks_inbound`, `webhooks_outbound` - webhooks.
- `src/modules/reference/erp_instances`, `src/modules/reference/tenancy` - reference data.
- `ui/` - React operator console (pages: Overview, Orders, Order detail, Order events, Conflict resolution, Dead letters, ERP instances, Mappings, Subsidiaries, Tenants, Notifications, User settings, Login).
- `erp-agent-service/` - FastAPI service that generates ERP adapter code and opens pull requests (agent.py 583 lines).
- `poc/` - configuration-engine POC (pydantic profile model, JMESPath extracts, REST_JSON and SAP_ODATA_V2 styles), with its own small frontend. Branch `poc/config-engine`; `poc/backend/app/engine/status.py` is untracked.

## Infrastructure Packages
- `infra/azure` - Terraform - current Azure deployment (14 modules).
- `infra/aws-odoo-poc` - Terraform - superseded AWS Odoo POC (state files ignored by git).
- Dockerfiles: api, worker, agent, mcp, mocks, odoo, keycloak. `docker-compose.yml` for local.

## Shared Packages
- `src/shared/*` - Utilities and clients (config, eventsourcing, messaging, identity, secrets, llm, erp_auth, erp_probe, net, persistence, monitoring, types).

## Tooling and Scripts
- `scripts/` - local run (sh, ps1, cmd), deploy_azure.sh, lock.sh, install-hooks.sh, seed_demo.py, mock_netsuite.py, mock_sap.py, mcp_erp.py, dev_webhook_receiver.py, trigger_demo_conflicts.py, test_erp_flow.sh, odoo-boot.sh, _check.py, _reset.py.

## Test Packages
- Module tests under each `src/modules/*/tests` - Unit and property.
- `tests/integration` (10 files, 1,412 lines) - Integration (Postgres, GraphQL, adapters against mocks, MCP).
- `tests/e2e` (3 files, 140 lines) - End to end.
- `ui` - no test suite found in `ui/src`.

## Total Count
- **Total packages:** 22 (counting each module, ui, erp-agent-service, poc, two Terraform roots, scripts).
- **Application:** 17
- **Infrastructure:** 2
- **Shared:** 1 (`src/shared`, 12 subpackages)
- **Test:** 2 (`tests/integration`, `tests/e2e`) plus per-module tests
