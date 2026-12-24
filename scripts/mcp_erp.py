"""Dev-only MCP server that drives an ERP through the platform's real adapter port. NOT shipped.

One ERP-agnostic Model Context Protocol server: pick the ERP with `--erp-type`
(`NETSUITE`/`SAP`), point it at an `ErpTarget` (base_url + credentials + secret), and it
exposes the adapter's operations as MCP tools. Because it calls the *same* `ErpAdapter` the
platform's delivery path uses, pointing it at a mock vs a real account is config-only — the
adapter cannot tell the difference (ADR-0026).

NetSuite is driven through `ConfigEngineAdapter` (BE-15: the same engine `registry.py`
uses for delivery, instantiated separately here — this tooling never goes through
`build_adapter_registry`, so it can never change platform routing). SAP stays on the real
`SapAdapter` directly: it is deliberately never registered for delivery (ADR-0021/0022/0026),
so there is no config-engine `Profile` for it to run.

Tools (the real port operations, not a demo simulation):
  * list_customer_orders(customer_id)   -> ErpAdapter.fetch_partner_orders
  * get_order_status(erp_order_id)      -> ErpAdapter.fetch_status
  * list_shipments(erp_order_id)        -> ErpAdapter.fetch_shipments
  * list_invoices(erp_order_id)         -> ErpAdapter.fetch_invoices
  * submit_order(erp_customer_id, lines, order_id)  -> ErpAdapter.submit   (write-capable ERPs)
  * cancel_order(erp_order_id)          -> ErpAdapter.cancel               (write-capable ERPs)
  * list_items()                        -> ErpAdapter.list_items          (write-capable ERPs)
  * list_customers()                    -> ErpAdapter.list_customers      (write-capable ERPs)
NetSuite is write-capable; SAP is read-only (no create/cancel wired — ADR-0026), so its
server exposes only the read tools. list_items/list_customers exist so a caller can find a
valid SKU/customer id to put in submit_order's lines instead of being handed one — they're
capability-gated (getattr, like fetch_order — ADR-0027's pattern), not on the ErpAdapter
Protocol, since no production code calls them; an adapter that hasn't implemented them yet
just reports no items/customers rather than erroring.

Transport: stateless Streamable HTTP on `/mcp`. Optional bearer token (`MCP_AUTH_TOKEN`).
The `*_op` functions are plain (no MCP SDK) so they are testable against the real mocks; the
MCP SDK and uvicorn are imported lazily. The adapters are imported from `src/` — the adapter
path is framework-free stdlib, so it runs in this isolated SDK venv with no app deps. Run:

    python -m pip install -r requirements-mcp.txt   # in an isolated venv
    # NetSuite (start the mock first): python -m scripts.mock_netsuite --port 8075
    ERP_SECRET='{"consumer_secret":"cs","token_secret":"ts"}' \\
    python -m scripts.mcp_erp --erp-type NETSUITE --port 8077 --base-url http://127.0.0.1:8075 \\
        --credentials-json '{"account_id":"MOCK","consumer_key":"ck","token_id":"ti"}'
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.config_engine.application.engine_adapter import (
    ConfigEngineAdapter,
)
from src.modules.integration.erp.config_engine.infrastructure.builtin_profiles import (
    BuiltinProfileRepository,
)
from src.modules.integration.erp.config_engine.infrastructure.http_executor import (
    OdooJsonRpcSender,
    RestHttpSender,
)
from src.modules.integration.erp.infrastructure.sap_adapter import SapAdapter

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer
    from src.modules.integration.erp.application.ports import ErpAdapter

_DEFAULT_PORT = 8077

# The MCP server's OWN adapter selection — deliberately not the platform's
# build_adapter_registry, so this tooling never changes platform routing (ADR-0026).
_ADAPTERS: dict[str, Any] = {
    "NETSUITE": lambda timeout: ConfigEngineAdapter(
        "NETSUITE",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),  # unused by NetSuite's REST_JSON profile
        timeout_seconds=timeout,
    ),
    "SAP": lambda timeout: SapAdapter(timeout_seconds=timeout),
}
# Which ERP types get the write tools (submit/cancel). SAP is read-only (ADR-0026).
_WRITE_CAPABLE = frozenset({"NETSUITE"})


# --- pure operations (no MCP SDK; testable against the real mocks) ----------------------
def _build_order_payload(
    erp_customer_id: str, lines: list[dict[str, Any]], order_id: str
) -> dict[str, Any]:
    """Turn the MCP tool's simple line list into the ERP-neutral order payload the adapter
    expects. `unit_price` (a number) becomes the `{"amount","currency"}` money shape."""
    built: list[dict[str, Any]] = []
    for line in lines or []:
        entry: dict[str, Any] = {
            "product_key": str(line.get("product_key", "")),
            "quantity": line.get("quantity", 1),
        }
        amount = line.get("unit_price")
        if amount is not None:
            entry["unit_price"] = {
                "amount": str(amount),
                "currency": str(line.get("currency", "USD")),
            }
        built.append(entry)
    payload: dict[str, Any] = {"erp_customer_id": erp_customer_id, "lines": built}
    if order_id:
        payload["order_id"] = order_id
    return payload


def list_customer_orders_op(
    adapter: ErpAdapter, target: ErpTarget, customer_id: str
) -> list[dict[str, Any]]:
    return [asdict(order) for order in adapter.fetch_partner_orders(target, customer_id)]


def get_order_status_op(
    adapter: ErpAdapter, target: ErpTarget, erp_order_id: str
) -> dict[str, str]:
    return adapter.fetch_status(target, erp_order_id) or {"status": "", "status_text": "not found"}


def list_shipments_op(
    adapter: ErpAdapter, target: ErpTarget, erp_order_id: str
) -> list[dict[str, Any]]:
    return [asdict(shipment) for shipment in adapter.fetch_shipments(target, erp_order_id)]


def list_invoices_op(
    adapter: ErpAdapter, target: ErpTarget, erp_order_id: str
) -> list[dict[str, Any]]:
    return [asdict(invoice) for invoice in adapter.fetch_invoices(target, erp_order_id)]


def submit_order_op(
    adapter: ErpAdapter,
    target: ErpTarget,
    erp_customer_id: str,
    lines: list[dict[str, Any]],
    order_id: str = "",
) -> dict[str, Any]:
    payload = _build_order_payload(erp_customer_id, lines, order_id)
    return asdict(adapter.submit(target, payload))


def cancel_order_op(adapter: ErpAdapter, target: ErpTarget, erp_order_id: str) -> dict[str, Any]:
    return asdict(adapter.cancel(target, erp_order_id))


def list_items_op(adapter: ErpAdapter, target: ErpTarget) -> list[dict[str, Any]]:
    list_fn = getattr(adapter, "list_items", None)
    return list_fn(target) if list_fn is not None else []


def list_customers_op(adapter: ErpAdapter, target: ErpTarget) -> list[str]:
    list_fn = getattr(adapter, "list_customers", None)
    return list_fn(target) if list_fn is not None else []


def build_target(
    erp_type: str, base_url: str, credentials: dict[str, str], secret: str
) -> ErpTarget:
    return ErpTarget(
        erp_type=erp_type.upper(), base_url=base_url, credentials=credentials, secret=secret
    )


def build_adapter(erp_type: str, timeout_seconds: float = 10.0) -> ErpAdapter:
    factory = _ADAPTERS.get(erp_type.upper())
    if factory is None:
        raise SystemExit(f"unknown --erp-type {erp_type!r}; expected one of {sorted(_ADAPTERS)}")
    return factory(timeout_seconds)  # type: ignore[no-any-return]


# --- MCP server wiring (SDK imported lazily so the ops above stay importable alone) -----
def build_server(erp_type: str, adapter: ErpAdapter, target: ErpTarget) -> MCPServer:
    """Construct the MCP server for one ERP: read tools always, write tools (submit/cancel)
    only for write-capable ERP types. Imports the MCP SDK lazily."""
    from mcp.server.mcpserver import MCPServer

    name = erp_type.upper()
    mcp = MCPServer(f"erp-{name.lower()}")

    @mcp.tool()
    def list_customer_orders(customer_id: str) -> list[dict[str, Any]]:
        """List sales orders that already exist in the ERP for a customer (the ERP's own
        customer id), each with its line items."""
        return list_customer_orders_op(adapter, target, customer_id)

    @mcp.tool()
    def get_order_status(erp_order_id: str) -> dict[str, str]:
        """Read one sales order's current status from the ERP by its ERP order id."""
        return get_order_status_op(adapter, target, erp_order_id)

    @mcp.tool()
    def list_shipments(erp_order_id: str) -> list[dict[str, Any]]:
        """List the fulfillment/delivery documents the ERP produced for a sales order."""
        return list_shipments_op(adapter, target, erp_order_id)

    @mcp.tool()
    def list_invoices(erp_order_id: str) -> list[dict[str, Any]]:
        """List the posted customer invoices the ERP produced for a sales order."""
        return list_invoices_op(adapter, target, erp_order_id)

    if name in _WRITE_CAPABLE:

        @mcp.tool()
        def submit_order(
            erp_customer_id: str, lines: list[dict[str, Any]], order_id: str = ""
        ) -> dict[str, Any]:
            """Create a sales order in the ERP for a customer (the ERP's own customer id).
            lines: [{"product_key": SKU, "quantity": n, "unit_price"?: amount, "currency"?}].
            order_id is an optional idempotency key (written to the ERP's external id)."""
            return submit_order_op(adapter, target, erp_customer_id, lines, order_id)

        @mcp.tool()
        def cancel_order(erp_order_id: str) -> dict[str, Any]:
            """Cancel a sales order in the ERP by its ERP order id."""
            return cancel_order_op(adapter, target, erp_order_id)

        @mcp.tool()
        def list_items() -> list[dict[str, Any]]:
            """List known items (SKU + the ERP's internal item id) that an order's lines can
            reference in submit_order. Use this instead of guessing a SKU."""
            return list_items_op(adapter, target)

        @mcp.tool()
        def list_customers() -> list[str]:
            """List known customer ids that submit_order can place an order for. Use this
            instead of guessing a customer id."""
            return list_customers_op(adapter, target)

    return mcp


class _BearerAuth:
    """Minimal pure-ASGI guard: reject HTTP requests without `Authorization: Bearer <token>`
    when a token is configured. Transport-agnostic; non-HTTP scopes (lifespan) pass through."""

    def __init__(self, app: object, token: str) -> None:
        self._app = app
        self._token = token

    async def __call__(self, scope: dict[str, object], receive: object, send: object) -> None:
        if scope.get("type") == "http":
            headers = dict(scope.get("headers") or [])
            provided = headers.get(b"authorization", b"").decode("utf-8")
            if provided != f"Bearer {self._token}":
                await send(  # type: ignore[operator]
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send(  # type: ignore[operator]
                    {"type": "http.response.body", "body": b'{"error":"unauthorized"}'}
                )
                return
        await self._app(scope, receive, send)  # type: ignore[operator]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--erp-type", default=os.environ.get("ERP_TYPE", "NETSUITE"))
    # 0.0.0.0 so Container Apps ingress can reach it (same as the mocks).
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=_DEFAULT_PORT)
    parser.add_argument("--base-url", default=os.environ.get("ERP_BASE_URL", ""))
    parser.add_argument("--credentials-json", default=os.environ.get("ERP_CREDENTIALS_JSON", "{}"))
    parser.add_argument("--secret", default=os.environ.get("ERP_SECRET", ""))
    parser.add_argument("--auth-token", default=os.environ.get("MCP_AUTH_TOKEN"))
    args = parser.parse_args()

    if not args.base_url:
        raise SystemExit("--base-url (or ERP_BASE_URL) is required")
    try:
        credentials = json.loads(args.credentials_json)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"--credentials-json is not valid JSON: {exc}") from exc

    erp_type = args.erp_type.upper()
    target = build_target(erp_type, args.base_url, credentials, args.secret)
    adapter = build_adapter(erp_type)
    mcp = build_server(erp_type, adapter, target)

    from mcp.server.transport_security import TransportSecuritySettings

    # Stateless per the 2026-07-28 spec. DNS-rebinding protection off: this dev/test aid is
    # reached via several hostnames (localhost, container name, ingress FQDN); the bearer
    # token and the ingress are the real controls.
    app = mcp.streamable_http_app(
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    if args.auth_token:
        app = _BearerAuth(app, args.auth_token)

    import uvicorn

    writable = "write+read" if erp_type in _WRITE_CAPABLE else "read-only"
    print(f"{erp_type} MCP server ({writable}) on http://{args.host}:{args.port}/mcp", flush=True)
    print(f"driving {erp_type} adapter against {args.base_url}", flush=True)
    guarded = "required" if args.auth_token else "NOT set (open endpoint)"
    print(f"bearer token {guarded}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
