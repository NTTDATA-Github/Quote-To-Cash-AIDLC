# ERP MCP server (NetSuite + SAP)

`scripts/mcp_erp.py` puts an **agent-callable front door** on an ERP. An MCP client (Kiro,
Claude, Cursor, …) connects to it and gets tools that drive the ERP through the platform's
**real `ErpAdapter`** — so pointing it at a mock vs a real account is config-only, exactly as
the platform's own delivery path works. Design: [ADR-0026](adr/0026-mcp-over-erp-adapter-port.md).

One server, selected by `--erp-type`:

| ERP | Tools | Backed by |
|---|---|---|
| `NETSUITE` | `list_customer_orders`, `get_order_status`, `list_shipments`, `list_invoices`, `submit_order`, `cancel_order`, `list_items`, `list_customers` | `NetSuiteAdapter` (SuiteTalk REST, OAuth 1.0a) |
| `SAP` | `list_customer_orders`, `get_order_status`, `list_shipments`, `list_invoices` (read-only) | `SapAdapter` (OData, Basic auth) |

`list_items`/`list_customers` exist so an agent can find a valid SKU/customer id before
calling `submit_order`, instead of guessing one or being handed one — they're deliberately
capability-gated (`getattr`, not on the `ErpAdapter` Protocol), same pattern as `fetch_order`
(ADR-0027): SAP doesn't implement them (it has no `submit_order` to feed anyway), and the op
degrades to an empty list rather than erroring. They never create a customer or item — see
"Why not auto-create?" below.

SAP is **read-only** — no `submit_order`/`cancel_order` (ADR-0026). The old demo-only
fulfill/invoice/bill tools are gone; those ERP-side events are produced by the ERP and read
back via `list_shipments`/`list_invoices`. To drive the *mock's* simulated lifecycle, use the
mock's own `/demo` Swagger (`/docs`).

### Why not auto-create a missing item/customer?

Deliberately out of scope, on the mock too: items/customers carry pricing, tax codes and GL
mappings that aren't for an LLM to invent, and `--base-url` pointing at a real account instead
of the mock is a one-flag swap (see "Point to a real account" below) — a habit of inventing
master data would carry straight over. `list_items`/`list_customers` are read-only on purpose.

## Why a separate environment

The MCP SDK v2 needs a newer pydantic than the app pins, so it **cannot** go in the app
`.venv` or `pyproject.toml`. Its deps live in `requirements-mcp.txt` and install into their
own venv or container. The adapters it imports from `src/` are framework-free stdlib, so they
run in that isolated venv with no app deps.

## Run it locally

Two terminals, plus an isolated venv for the MCP server (the SDK install needs the corporate
CA because of Zscaler).

```bash
# one-time
python -m venv .venv-mcp
.venv-mcp/Scripts/python -m pip install --cert .build-ca/corporate-ca-bundle.crt -r requirements-mcp.txt
```

### NetSuite (write + read)

```bash
# terminal A — mock NetSuite with TBA verification on (app venv)
python -m scripts.mock_netsuite --port 8075 \
  --consumer-secret cs --token-secret ts

# terminal B — the MCP server (isolated venv), signing against the mock
.venv-mcp/Scripts/python -m scripts.mcp_erp --erp-type NETSUITE --port 8077 \
  --base-url http://127.0.0.1:8075 \
  --credentials-json '{"account_id":"MOCK","consumer_key":"ck","token_id":"ti"}' \
  --secret '{"consumer_secret":"cs","token_secret":"ts"}'
```

### SAP (read-only)

```bash
# terminal A — mock SAP (app venv)
python -m scripts.mock_sap --port 8076 --username demo --password demo

# terminal B — the MCP server (isolated venv)
.venv-mcp/Scripts/python -m scripts.mcp_erp --erp-type SAP --port 8078 \
  --base-url http://127.0.0.1:8076 \
  --credentials-json '{"username":"demo"}' --secret demo
```

Each endpoint is `http://127.0.0.1:<port>/mcp`. Set `MCP_AUTH_TOKEN` (or `--auth-token`) to
require `Authorization: Bearer <token>`. Flags also read from env: `ERP_TYPE`, `ERP_BASE_URL`,
`ERP_CREDENTIALS_JSON`, `ERP_SECRET`, `MCP_AUTH_TOKEN`.

### Point to a real account

Change `--base-url` to the real ERP and supply real credentials/secret — nothing else
changes. The adapter cannot tell the mock from a real account.

## Connect Kiro

```json
{
  "mcpServers": {
    "netsuite": { "url": "http://127.0.0.1:8077/mcp", "disabled": false },
    "sap":      { "url": "http://127.0.0.1:8078/mcp", "disabled": false }
  }
}
```

Add `"headers": { "Authorization": "Bearer ${MCP_AUTH_TOKEN}" }` when a token is set. For a
deployed server the `url` is the HTTPS Container App URL (Kiro allows plain HTTP only for
localhost).

## Deploy

Both ERPs deploy as Container Apps (`infra/azure/modules/mocks`): `mock_netsuite` + `mock_sap`
(the mocks image) and `mock_netsuite_mcp` + `mock_sap_mcp` (the `Dockerfile.mcp` image, one
image, `--erp-type` per app). `scripts/deploy_azure.sh` builds/pushes/rolls them;
`.github/workflows/support-images.yml` builds the images in CI. The Terraform outputs
`mock_netsuite_mcp_url` and `mock_sap_mcp_url` are the endpoints to hand to clients. Set
`TF_VAR_mcp_auth_token` to require a bearer token.
