"""End-to-end parity proof: the config-driven `ConfigEngineAdapter`, running the built-in
NetSuite `Profile`, against the SAME faithful in-process mock NetSuite used to prove the
hand-written `NetSuiteAdapter` during the migration (that adapter and its own test against
this mock are since deleted, BE-15, adapter retirement finished).

Deliberately mirrors that adapter's scenarios one for one — real OAuth1 signing, the mock's own
independent signature re-verification, the real `204 + Location` create contract, external-id
idempotency, SuiteQL reads, cancel — so a green run here is direct evidence the engine (profile
+ executor + `RestHttpSender`) reproduces the adapter's wire behavior, not just its Python API.
"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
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
from src.modules.integration.erp.domain.status_mapping import CanonicalStatus, map_native_status

if TYPE_CHECKING:
    from collections.abc import Iterator

_CONSUMER_SECRET = "consumer-secret-value"
_TOKEN_SECRET = "token-secret-value"


@pytest.fixture
def mock_netsuite() -> Iterator[tuple[str, MockNetSuiteState]]:
    state = seed_default(MockNetSuiteState())
    handler = make_handler(state, consumer_secret=_CONSUMER_SECRET, token_secret=_TOKEN_SECRET)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        yield f"http://{host}:{port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _adapter() -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "NETSUITE",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),  # unused by a REST_JSON profile
        timeout_seconds=5.0,
    )


def _target(base_url: str) -> ErpTarget:
    return ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
    )


def _order_payload() -> dict[str, object]:
    return {
        "order_id": "ord_e2e_1",
        "erp_customer_id": "101",
        "lines": [
            {
                "product_key": "ANVIL",
                "quantity": 2,
                "unit_price": {"amount": "19.99", "currency": "USD"},
            },
            {"product_key": "SPRING", "quantity": 5},
        ],
    }


def test_submit_fetch_fulfill_invoice_cancel_end_to_end(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    target = _target(base_url)
    adapter = _adapter()

    result = adapter.submit(target, _order_payload())
    assert result.success, result.error
    order_id = result.erp_order_id
    assert order_id is not None
    assert order_id in state.transactions

    before = len(state.transactions)
    again = adapter.submit(target, _order_payload())
    assert again.success
    assert again.erp_order_id == order_id
    assert len(state.transactions) == before

    fields = adapter.fetch_status(target, order_id)
    assert fields is not None
    assert map_native_status("NETSUITE", fields) is CanonicalStatus.CONFIRMED

    state.add_fulfillment(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])
    state.add_invoice(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])

    shipments = adapter.fetch_shipments(target, order_id)
    assert len(shipments) == 1
    assert shipments[0].lines[0].product_key == "ANVIL"
    assert shipments[0].lines[0].quantity == "2"

    invoices = adapter.fetch_invoices(target, order_id)
    assert len(invoices) == 1
    assert invoices[0].lines[0].product_key == "ANVIL"

    partner_orders = adapter.fetch_partner_orders(target, "101")
    assert any(o.erp_order_id == order_id for o in partner_orders)

    cancelled = adapter.cancel(target, order_id)
    assert cancelled.success
    assert adapter.fetch_status(target, order_id) is None


def test_submit_rejects_an_incomplete_ship_address(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, _ = mock_netsuite
    payload = _order_payload()
    payload["ship_to"] = "Somewhere, Unknown"
    result = _adapter().submit(_target(base_url), payload)
    assert not result.success
    assert result.terminal
    assert result.error is not None and "address" in result.error.lower()


def test_submit_rejects_a_duplicate_po_for_the_same_customer(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, _ = mock_netsuite
    adapter = _adapter()
    target = _target(base_url)
    first = dict(_order_payload(), order_id="ord_e2e_dup_1", client_reference="PO-dup-1")
    assert adapter.submit(target, first).success

    second = dict(_order_payload(), order_id="ord_e2e_dup_2", client_reference="PO-dup-1")
    result = adapter.submit(target, second)
    assert not result.success
    assert result.terminal
    assert result.error is not None and "already exists" in result.error.lower()


def test_submit_rejects_a_customer_on_credit_hold(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    state.on_hold.add("101")
    result = _adapter().submit(_target(base_url), _order_payload())
    assert not result.success
    assert result.terminal
    assert result.error is not None and "hold" in result.error.lower()


def test_a_bad_signature_is_rejected(mock_netsuite: tuple[str, MockNetSuiteState]) -> None:
    base_url, _ = mock_netsuite
    target = ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": "WRONG"}),
    )
    result = _adapter().submit(target, _order_payload())
    assert not result.success
    assert result.terminal


def test_fetch_order_reads_an_existing_orders_current_lines(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    adapter = _adapter()
    seeded = state.find_by_external_id("PO-10492")
    assert seeded is not None
    order = adapter.fetch_order(_target(base_url), seeded.internal_id)
    assert order is not None
    by_key = {line.product_key: line for line in order.lines}
    assert by_key["ANVIL"].quantity == "2"
    assert by_key["ANVIL"].unit_price == "19.99"
    assert adapter.fetch_order(_target(base_url), "999999") is None


def test_connection_succeeds_and_surfaces_a_bad_signature(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, _ = mock_netsuite
    adapter = _adapter()
    assert adapter.test_connection(_target(base_url)) is None
    bad_target = ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": "WRONG"}),
    )
    assert adapter.test_connection(bad_target) is not None
