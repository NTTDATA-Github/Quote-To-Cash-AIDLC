"""The adapter-backed MCP server's operations (`scripts/mcp_erp.py`), driven against the
real in-process mocks for both ERPs, plus the bearer-auth middleware.

`mcp_erp.py` only glues these `*_op` functions onto MCP tools; the substance is that each op
calls the platform's real `ErpAdapter` (NetSuite over OAuth-signed SuiteTalk REST, SAP over
Basic-auth OData), so pointing at a mock vs a real account is config-only. This exercises
that end to end over loopback. The MCP SDK is not imported (lazy in `build_server`/`main`),
so this needs only the app venv. Pure stdlib + loopback → runs in the offline gate.
"""

from __future__ import annotations

import asyncio
import json
import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest
from scripts.mcp_erp import (
    _BearerAuth,
    build_adapter,
    build_target,
    cancel_order_op,
    get_order_status_op,
    list_customer_orders_op,
    list_customers_op,
    list_items_op,
    submit_order_op,
)
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from scripts.mock_sap import make_handler as make_sap_handler
from scripts.mock_sap import seed_default as seed_sap

if TYPE_CHECKING:
    from collections.abc import Iterator

_NS_CONSUMER_SECRET = "consumer-secret-value"
_NS_TOKEN_SECRET = "token-secret-value"


# --- NetSuite (write + read) against the mock, OAuth-signed ----------------------------
@pytest.fixture
def netsuite_url() -> Iterator[str]:
    state = seed_default(MockNetSuiteState())
    handler = make_handler(
        state,
        consumer_secret=_NS_CONSUMER_SECRET,
        token_secret=_NS_TOKEN_SECRET,
        webhook_url="",
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _netsuite_target(base_url: str) -> object:
    return build_target(
        "NETSUITE",
        base_url,
        {"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        json.dumps({"consumer_secret": _NS_CONSUMER_SECRET, "token_secret": _NS_TOKEN_SECRET}),
    )


def test_netsuite_submit_then_read_then_cancel(netsuite_url: str) -> None:
    adapter = build_adapter("NETSUITE")
    target = _netsuite_target(netsuite_url)

    created = submit_order_op(
        adapter, target, "101", [{"product_key": "ANVIL", "quantity": 2}], order_id="PO-MCP-1"
    )
    assert created["success"] is True
    erp_order_id = created["erp_order_id"]
    assert erp_order_id

    status = get_order_status_op(adapter, target, erp_order_id)
    assert status["status"]  # NetSuite returns a human status like "Pending Fulfillment"

    orders = list_customer_orders_op(adapter, target, "101")
    refs = {o["client_reference"] for o in orders}
    assert {"PO-10492", "PO-10493"} <= refs  # the seeded orders are visible

    cancelled = cancel_order_op(adapter, target, erp_order_id)
    assert cancelled["success"] is True


def test_netsuite_submit_is_idempotent_on_order_id(netsuite_url: str) -> None:
    adapter = build_adapter("NETSUITE")
    target = _netsuite_target(netsuite_url)
    first = submit_order_op(
        adapter, target, "101", [{"product_key": "GEAR", "quantity": 1}], "PO-DUP"
    )
    second = submit_order_op(
        adapter, target, "101", [{"product_key": "GEAR", "quantity": 1}], "PO-DUP"
    )
    assert first["erp_order_id"] == second["erp_order_id"]


def test_netsuite_accepts_signature_signed_as_https(netsuite_url: str) -> None:
    """A Container App's ingress terminates TLS, so the real adapter signs against an https
    base_url while the mock (local or cloud) may see the request arrive as plain http behind
    that proxy. The mock must verify a signature computed either way, not just the scheme its
    socket happens to be speaking - a scheme mismatch here reads as "Invalid login attempt"
    with no other clue (regression: this silently broke every NetSuite MCP tool in staging)."""
    import urllib.request

    from src.modules.integration.erp.config_engine.infrastructure.oauth1 import (
        oauth1_authorization_header,
    )

    target = _netsuite_target(netsuite_url)
    suiteql_path = "/services/rest/query/v1/suiteql"
    https_url = "https://" + netsuite_url.removeprefix("http://") + suiteql_path
    auth = oauth1_authorization_header(
        "POST",
        https_url,
        account_id=target.credentials["account_id"],
        consumer_key=target.credentials["consumer_key"],
        token_id=target.credentials["token_id"],
        consumer_secret=_NS_CONSUMER_SECRET,
        token_secret=_NS_TOKEN_SECRET,
        nonce="testnonce1234567890",
        timestamp="1700000000",
    )
    body = json.dumps({"q": "SELECT id FROM customer"}).encode()
    request = urllib.request.Request(
        netsuite_url + suiteql_path,
        data=body,
        headers={"Authorization": auth, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.status == 200


def test_netsuite_list_items_and_customers(netsuite_url: str) -> None:
    adapter = build_adapter("NETSUITE")
    target = _netsuite_target(netsuite_url)

    items = list_items_op(adapter, target)
    assert {"sku": "ANVIL", "item_id": "201"} in items
    assert {"sku": "SPRING", "item_id": "202"} in items

    customers = list_customers_op(adapter, target)
    assert customers == ["101"]


def test_sap_has_no_list_items_or_customers(sap_url: str) -> None:
    """SAP's adapter doesn't implement these (capability-gated, not required by the
    Protocol) - the op degrades to an empty list rather than erroring."""
    adapter = build_adapter("SAP")
    target = _sap_target(sap_url)
    assert list_items_op(adapter, target) == []
    assert list_customers_op(adapter, target) == []


# --- SAP (read-only) against the mock, Basic-auth OData --------------------------------
@pytest.fixture
def sap_url() -> Iterator[str]:
    handler = make_sap_handler(seed_sap(), username="demo", password="demo", webhook_url="")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _sap_target(base_url: str) -> object:
    return build_target("SAP", base_url, {"username": "demo"}, "demo")


def test_sap_read_orders_and_status(sap_url: str) -> None:
    adapter = build_adapter("SAP")
    target = _sap_target(sap_url)

    orders = list_customer_orders_op(adapter, target, "0001000001")
    assert len(orders) == 10
    assert orders[0]["erp_order_id"] == "0000090001"

    status = get_order_status_op(adapter, target, "0000090001")
    assert status == {"status": "A", "status_text": "Not Processed"}


def test_sap_submit_is_read_only(sap_url: str) -> None:
    adapter = build_adapter("SAP")
    result = submit_order_op(adapter, _sap_target(sap_url), "0001000001", [], order_id="X")
    assert result["success"] is False
    assert result["terminal"] is True
    assert "read-only" in (result["error"] or "")


def test_unknown_erp_type_is_rejected() -> None:
    with pytest.raises(SystemExit, match="unknown --erp-type"):
        build_adapter("ORACLE")


# --- _BearerAuth middleware (pure ASGI, offline) ---------------------------------------
async def _noop_receive() -> dict[str, object]:
    return {}


def test_bearer_auth_rejects_missing_token() -> None:
    sent: list[dict[str, object]] = []
    reached: list[bool] = []

    async def downstream(scope: object, receive: object, send: object) -> None:
        reached.append(True)

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    asyncio.run(
        _BearerAuth(downstream, "tok")({"type": "http", "headers": []}, _noop_receive, send)
    )
    assert reached == []
    assert sent[0]["status"] == 401


def test_bearer_auth_allows_correct_token() -> None:
    reached: list[bool] = []

    async def downstream(scope: object, receive: object, send: object) -> None:
        reached.append(True)

    async def send(message: dict[str, object]) -> None:
        pass

    scope = {"type": "http", "headers": [(b"authorization", b"Bearer tok")]}
    asyncio.run(_BearerAuth(downstream, "tok")(scope, _noop_receive, send))
    assert reached == [True]


def test_bearer_auth_passes_non_http_scopes() -> None:
    seen: list[object] = []

    async def downstream(scope: dict[str, object], receive: object, send: object) -> None:
        seen.append(scope["type"])

    async def send(message: dict[str, object]) -> None:
        pass

    asyncio.run(_BearerAuth(downstream, "tok")({"type": "lifespan"}, _noop_receive, send))
    assert seen == ["lifespan"]
