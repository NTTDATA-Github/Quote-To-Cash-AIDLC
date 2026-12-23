# Dependencies

## Internal Dependencies

```mermaid
flowchart TD
    api["src.api"] --> composition["src.composition"]
    worker["src.worker"] --> composition
    composition --> sales["src.modules.sales"]
    composition --> integration["src.modules.integration"]
    composition --> reference["src.modules.reference"]
    integration --> reference
    sales --> shared["src.shared"]
    integration --> shared
    reference --> shared
    mcp["scripts/mcp_erp.py"] --> integration
```

Text alternative: api and worker depend on composition, which depends on all three module groups. integration depends on reference. All module groups depend on shared. The MCP script imports adapters directly.

### src.modules.integration depends on src.modules.reference
- **Type:** Compile.
- **Reason:** delivery and reconcile need ERP instance and binding data. The reverse is forbidden by import-linter.

### src.modules.* must not import azure, fastapi, strawberry
- **Type:** Contract (import-linter, `pyproject.toml` 91-127).
- **Reason:** framework-free domain and application layers.

### sales.quoting holds the subsidiary route
- **Type:** Runtime coupling through composition.
- **Reason:** `reference` cannot see routes, so instance deletion checks are wired in `composition.py`.

## External Dependencies

### fastapi
- **Version:** 0.115.0
- **Purpose:** HTTP API.
- **License:** MIT.

### strawberry-graphql
- **Purpose:** GraphQL schema.
- **License:** MIT.

### httpx
- **Version:** 0.27.2
- **Purpose:** ERP, webhook and LLM HTTP calls.
- **License:** BSD-3-Clause.

### alembic, sqlalchemy
- **Version:** alembic 1.13.3
- **Purpose:** migrations and database access.
- **License:** MIT.

### azure-servicebus, azure-keyvault-secrets, azure-identity, azure-monitor-query
- **Version:** 7.12.3, 4.9.0, 1.19.0, 2.0.0
- **Purpose:** Azure messaging, secrets, identity, metrics.
- **License:** MIT.

### pydantic
- **Purpose:** settings and models.
- **License:** MIT.

### react, react-router-dom, @tanstack/react-query, vite, typescript
- **Version:** 18.3, 6.26, 5.59, 5.4, 5.6
- **Purpose:** UI.
- **License:** MIT (TypeScript: Apache-2.0).
