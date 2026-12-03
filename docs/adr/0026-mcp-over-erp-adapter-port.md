# ADR-0026: The MCP server drives ERPs through the real adapter port, not the mock's demo surface

| | |
|---|---|
| Status | Proposed (supersedes [0025](0025-mock-netsuite-mcp-server.md)) |
| Affects | `scripts/mcp_erp.py` (new, replaces `scripts/mcp_netsuite.py`), `src/modules/integration/erp/infrastructure/sap_adapter.py` (new), `Dockerfile.mcp`, `requirements-mcp.txt`, `tests/integration/test_sap_adapter_against_mock.py` + `test_mcp_erp_ops.py` (new), `infra/azure/modules/mocks/`, `scripts/deploy_azure.sh`, `.github/workflows/support-images.yml`, `docs/mock-netsuite-mcp.md` → `docs/mcp-erp.md` |

## In one sentence

One ERP-agnostic MCP server exposes the platform's real `ErpAdapter` operations as tools —
selected by `--erp-type` and pointed at an `ErpTarget` (base_url + credentials + secret) —
so the same server drives NetSuite or SAP, against a mock or a real account, with the
mock↔real switch being config-only, exactly as the platform's own delivery path already works.

## Why this needed a decision

[ADR-0025](0025-mock-netsuite-mcp-server.md) built a NetSuite MCP server that forwarded to
the mock's unauthenticated `/demo` endpoints. That was a demo driver: `/demo` *simulates*
ERP-side events (an operator fulfilling or invoicing an order). The architect's actual ask
is an MCP server **for NetSuite** that works against a real account (the mock only standing
in because NetSuite is costly), and the same for **SAP**. That changes three things.

| Problem | Detail |
|---|---|
| `/demo` is not how a real ERP works | Against a live NetSuite you don't "fulfill" or "invoice" through the platform — a NetSuite user/SuiteScript does, and the platform *reads them back*. A real-capable server must use the operations the platform's adapter actually performs, not the mock's simulation shortcut. |
| The platform already solved mock↔real | The `NetSuiteAdapter` is stdlib-only, OAuth-signed, and switches mock↔real by changing only `ErpTarget.base_url` + the resolved secret. Re-deriving ERP logic in the MCP server would duplicate (and drift from) that. The MCP server should *reuse the adapter*. |
| SAP has no adapter, and is read-only today | SAP exists only as `scripts/mock_sap.py` — a read-only OData surface (`A_SalesOrder`/`A_SalesOrderItem`, Basic auth). The platform has no `SapAdapter` and routes SAP through generic onboarding (ADR-0021/0022). "Same for SAP" therefore means a new read adapter, and an honest "create not supported yet" rather than pretending. |

## The decision

**1. Tools = the adapter port's real operations.** The server exposes `submit_order`,
`get_order_status`, `list_customer_orders`, `list_shipments`, `list_invoices`,
`cancel_order` — each a thin call to the matching `ErpAdapter` method (`submit`,
`fetch_status`, `fetch_partner_orders`, `fetch_shipments`, `fetch_invoices`, `cancel`). These
are the operations that behave identically against a mock and a real account. The old
demo-only `fulfill`/`invoice`/`bill` tools are dropped; to drive the *mock's* simulated
lifecycle, the mock's own `/demo` Swagger still exists.

**2. One server, many ERPs, adapter-backed.** `scripts/mcp_erp.py` takes `--erp-type`
(`NETSUITE`/`SAP`/…), imports the matching adapter class directly from `src/`, builds an
`ErpTarget` from its own env/flags, and calls the port. Switching mock→real is `--base-url`
+ the secret. Write tools (`submit_order`/`cancel_order`) are registered only for
write-capable ERP types (NetSuite); SAP, being read-only, exposes only the read tools.

**3. A real `SapAdapter`, read side only.** `src/.../infrastructure/sap_adapter.py`
implements the port over SAP OData: `fetch_partner_orders` and `fetch_status` read
`A_SalesOrder`/`A_SalesOrderItem` (Basic auth, `$filter` sent for real SAP and also applied
client-side so it works against the filter-ignoring mock); `fetch_shipments`/`fetch_invoices`
return `[]` (the sales-order OData surface carries no delivery/billing documents);
`submit`/`cancel` return a terminal "read-only" `SubmissionResult`. `capabilities =
frozenset()`. Stdlib-only, same shape as `NetSuiteAdapter`.

**4. `SapAdapter` is NOT registered in `build_adapter_registry`.** Registering it would flip
SAP from "mapping-eligible via generic onboarding" to "has adapter" and change the platform's
routing semantics (ADR-0021/0022) — a separate decision, out of scope here. The MCP server
selects adapters through its *own* small map, so the platform registry and its routing are
untouched. Wiring SAP into the platform's delivery path later is a one-line registry change.

**5. The MCP server imports adapters directly, in its isolated venv.** The adapter path is
framework-free stdlib (confirmed: `ports.py` and `netsuite_adapter.py` import only
`dataclasses`/`typing`/stdlib; the one app import is `TYPE_CHECKING`-only), so it runs fine
in the SDK venv (pydantic 2.14) without dragging in the app's pinned graph. The image copies
the `src/` tree (not installed — just importable from the repo root). No app runtime deps
enter the MCP venv.

**6. The MCP server owns its own secret resolution.** It reads the ERP secret from its own
env (`ERP_SECRET` / per-ERP flags), not the platform's Key Vault — keeping it self-contained
and runnable without the app. Reusing stored platform connections is a possible later step.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Keep forwarding to the mock's `/demo` surface (ADR-0025) | Demo-only by construction — `/demo` simulates ERP-side events that don't exist on a real account. Can't become "real NetSuite" without a rewrite, which is this ADR. |
| A separate HTTP "ERP gateway" in the app venv that the MCP server calls | Cleanest dependency isolation, but a whole new service + deployment for no benefit here: the adapter is framework-free stdlib, so the MCP server imports it directly with zero dependency clash. Revisit if an adapter ever needs the app's pinned graph (DB, Key Vault). |
| One MCP server per ERP (`mcp_netsuite.py`, `mcp_sap.py`) | Duplicates the whole tool/transport/auth shell per ERP. The port is identical across ERPs, so a single `--erp-type`-parameterised server is the DRY, "same for SAP" answer. |
| Register `SapAdapter` in `build_adapter_registry` | Changes platform routing for SAP (ADR-0021/0022) as a side effect of a tooling change — not this ADR's call to make. Kept out; the MCP server selects adapters itself. |
| Make `SapAdapter` create/cancel orders | The mock has no write surface and real SAP order creation is a CSRF/deep-insert affair out of scope. Honest read-only beats a `submit` that only ever works against a fiction. |

## Consequences

| | |
|---|---|
| ✅ | The NetSuite MCP server now works against a *real* account by config alone — same signing, URL shaping and SuiteQL as the platform's delivery path, because it *is* that adapter. |
| ✅ | "Same for SAP" is real: one server, `--erp-type SAP`, backed by a genuine OData read adapter, mock↔real by config. |
| ✅ | The platform gains a reusable `SapAdapter` (reads), tested against the mock — a head start on full SAP delivery whenever that's wanted (register + add write ops). |
| ✅ | No duplicated ERP logic in the MCP layer; the adapter is the single source of truth. |
| ⚠️ | SAP is read-only: `submit_order`/`cancel_order` aren't offered for SAP. Correct today, but a visible capability gap vs NetSuite. |
| ⚠️ | The MCP image now copies the `src/` tree (dev/test aid only, not the product image). A src-layout change could ripple into the image's import path. |
| ⚠️ | NetSuite write tools do real writes against whatever `base_url`+secret they're given — pointed at a real account, `submit_order`/`cancel_order` create/delete real sales orders. The bearer token on the endpoint and careful credential handling are the controls. |
| ⚠️ | `SapAdapter` exists but is unregistered, so a reader of `build_adapter_registry` won't see SAP — the asymmetry is deliberate and documented here, but worth knowing. |

## Revisit when
- A real SAP sandbox with write access exists → add `submit`/`cancel` (OData deep insert +
  CSRF) and lift the read-only cap.
- The platform should actually deliver orders to SAP → register `SapAdapter` in
  `build_adapter_registry` and add its status mapper to `STATUS_MAPPERS` (a deliberate
  routing change, ADR-0021/0022).
- The MCP server should act as a reseller against *stored* platform connections rather than
  its own env config → reuse `ConnectionsResolver` + Key Vault (likely via the app venv).
