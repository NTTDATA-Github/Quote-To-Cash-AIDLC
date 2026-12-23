# Code Quality Assessment

## Test Coverage
- **Overall:** Fair to good on the backend. About 9,800 of 29,400 Python lines are tests. No coverage percentage is published.
- **Unit tests:** present in every module, including Hypothesis property tests for pure functions.
- **Integration tests:** `tests/integration` (Postgres, GraphQL, NetSuite and SAP adapters against mocks, MCP). Live tests self-skip without Postgres or Azure.
- **UI:** no automated tests in `ui/src`.

## Code Quality Indicators
- **Linting:** configured (ruff, import-linter contracts, mypy) and enforced by a pre-commit hook.
- **Code style:** consistent, `ruff format`.
- **Documentation:** good. 27 ADRs, AI-DLC trail, module docstrings.

## Technical Debt
- **Per-ERP code adapters** (`odoo_adapter.py` 539, `netsuite_adapter.py` 629, `sap_adapter.py` 230): every new ERP needs code, review and a deploy. This is the main thing the revamp removes.
- **Status mapping in code** (`status_mapping.py`): native-to-canonical rules can't be changed without a deploy.
- **Mapping is never executed:** approved mappings only launch code generation in `erp-agent-service`; the runtime ignores them.
- **No version recorded on orders:** nothing says which mapping or adapter version produced a given ERP request.
- **Retries:** attempt count hardcoded to 1; retry behaviour comes from Service Bus redelivery, not a per-ERP schedule.
- **Optional adapter methods through `getattr`** (`test_connection`, `fetch_order`): the port is not explicit about capabilities.
- **`src/composition.py` is 1,406 lines** and holds resolver logic (`_resolve_adapter_for`, `ErpInstancesResolver`, `_native_erp_probe_for`) that belongs in modules.
- **Operator GraphQL in two files** (`schema.py` 1,629, `types.py` 476): hard to navigate and to split by screen.
- **Subsidiary ERP company is one string** (`erp_company_id`): can't hold SAP's sales org, channel and division.
- **No product code cross-reference:** `product_key` is sent to the ERP unchanged.
- **No reseller-facing API:** orders enter only through operator `submit_order`, although the target UI expects an order API with keys and file intake.
- **Conflicts are per order** with no grouping by cause or connection-level failure.
- **Two SAP mock and adapter paths** (`sap_adapter.py`, `scripts/mock_sap.py`, MCP) that are not on the order path.
- **Repository clutter (untracked, not in git):** `.build-ca/` 1.3 GB, `.venv-mcp/` 91 MB, `.local/` 12 MB, `.hypothesis/`, `.playwright-mcp/`, `.claude/`. Terraform state for the AWS POC sits on disk but is git-ignored.

## Patterns and Anti-patterns
- **Good patterns:** ports and adapters with memory and Postgres twins; event-sourced orders; transactional outbox and inbox; import-linter enforced layering; secrets only by reference; SSRF guard on outbound calls; "AI suggests, never mutates" (ADR-0024).
- **Anti-patterns:**
  - Code generation as the onboarding path (`mapping/application/service.py`, `agent_launcher.py`, `erp-agent-service/`).
  - Wiring logic in the composition root (`src/composition.py` 514-528, 1076-1092).
  - Capability discovery through `getattr` (`composition.py`, `delivery.py`).
  - ERP catalog as a hardcoded dict (`reference/erp_instances/domain/erp_catalog.py`).

## Removal and Replacement Candidates (input to Requirements and Workflow Planning)

| Candidate | Size | Imported by | Proposed action | Risk |
|---|---|---|---|---|
| `integration/erp/infrastructure/odoo_adapter.py` | 539 | registry, tests | Replace with Odoo ERP type profile after parity tests | High: only live ERP path |
| `integration/erp/infrastructure/netsuite_adapter.py` | 629 | registry, tests, MCP | Replace with NetSuite profile (OAuth1) after parity | High |
| `integration/erp/infrastructure/sap_adapter.py` | 230 | `scripts/mcp_erp.py`, 1 integration test | Remove; SAP becomes a profile | Low |
| `stub_adapter.py`, `demo_adapter.py` | 101 | tests, demo seed | Replace with a profile-driven fake transport | Low |
| `integration/erp/domain/status_mapping.py` | 79 | delivery, reconcile | Replace with status rules in profiles | Medium |
| `integration/erp/infrastructure/registry.py` | 39 | composition | Replace with profile store lookup | Medium |
| `integration/mapping` code-generation path (`agent_launcher.py`, AWAITING_ADAPTER, ADAPTER_READY states) | about 400 | composition, GraphQL | Remove; mapping becomes part of the profile | Medium (migration of existing proposals) |
| `erp-agent-service/` | about 800 code lines | mapping launcher, Terraform `modules/agent`, Dockerfile.agent | Remove or repoint to drafting profiles (decision needed) | Medium |
| `reference/erp_instances/domain/erp_catalog.py` | small | erp_instances, GraphQL | Replace with ERP type store | Low |
| `scripts/mcp_erp.py`, `Dockerfile.mcp`, `requirements-mcp.txt`, ADR-0025/0026 | small | MCP tests | Rebuild on the new engine or remove (decision needed) | Low |
| `scripts/mock_sap.py`, `scripts/mock_netsuite.py`, `Dockerfile.mocks` | small | integration tests, Terraform `modules/mocks` | Keep as parity fixtures, then reassess | Low |
| `infra/aws-odoo-poc/` | 7 files | none | Remove (superseded by Azure, ADR-0023) | Low |
| `ui/src/features/admin/*` (current operator console) | about 55 files | n/a | Replace with the Admin console redesign | Medium |
| `poc/` | 44 files | none | Port the engine into `src/`, then remove | Low |
| Untracked clutter (`.build-ca/`, `.venv-mcp/`, `.local/`, caches) | about 1.4 GB on disk | none | Delete locally; extend `.gitignore` | None (not in git), but confirm before deleting |
