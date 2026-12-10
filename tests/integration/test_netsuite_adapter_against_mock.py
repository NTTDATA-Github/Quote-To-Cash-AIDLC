"""End-to-end: the real NetSuiteAdapter driving the faithful in-process mock NetSuite over
real OAuth-1.0a-signed HTTP on a loopback ephemeral port.

Unlike the unit tests (which mock the HTTP seam), this exercises the whole stack the way a
live NetSuite would: TBA signing, the SuiteTalk REST URL shapes, the `204 + Location` create
contract, external-id idempotency, SuiteQL reads, and record transforms. The mock
*independently* re-verifies the OAuth signature, so a green run proves the adapter signs
correctly — not merely that it sends a header. Needs no Postgres or cloud services: pure stdlib +
loopback sockets, so it runs in the offline gate (no self-skip).

This is the "plug and play" proof: the only difference between this and a live NetSuite is
`base_url` + the resolved secret.
"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.domain.status_mapping import CanonicalStatus, map_native_status
from src.modules.integration.erp.infrastructure.netsuite_adapter import NetSuiteAdapter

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
        "erp_customer_id": "101",  # seeded customer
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
    adapter = NetSuiteAdapter(timeout_seconds=5.0)

    # 1. submit -> creates a real salesOrder in the mock, returns its internal id
    result = adapter.submit(target, _order_payload())
    assert result.success, result.error
    order_id = result.erp_order_id
    assert order_id is not None
    assert order_id in state.transactions

    # 2. idempotent re-submit returns the SAME order (found by externalId), no duplicate
    before = len(state.transactions)
    again = adapter.submit(target, _order_payload())
    assert again.success
    assert again.erp_order_id == order_id
    assert len(state.transactions) == before

    # 3. fetch_status reads NetSuite's status and maps to the canonical lifecycle
    fields = adapter.fetch_status(target, order_id)
    assert fields is not None
    assert map_native_status("NETSUITE", fields) is CanonicalStatus.CONFIRMED

    # 4. a NetSuite-side partial fulfillment + invoice, then the adapter reads them back
    state.add_fulfillment(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])
    state.add_invoice(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])

    shipments = adapter.fetch_shipments(target, order_id)
    assert len(shipments) == 1
    assert shipments[0].lines[0].product_key == "ANVIL"
    assert shipments[0].lines[0].quantity == "2"

    invoices = adapter.fetch_invoices(target, order_id)
    assert len(invoices) == 1
    assert invoices[0].lines[0].product_key == "ANVIL"

    # 5. partner-order discovery reads the order back for the customer
    partner_orders = adapter.fetch_partner_orders(target, "101")
    assert any(o.erp_order_id == order_id for o in partner_orders)

    # 6. cancel deletes the order; fetch_status then reports it gone
    cancelled = adapter.cancel(target, order_id)
    assert cancelled.success
    assert adapter.fetch_status(target, order_id) is None


def test_submit_rejects_an_incomplete_ship_address(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, _ = mock_netsuite
    payload = _order_payload()
    payload["ship_to"] = "Somewhere, Unknown"  # no postal code
    result = NetSuiteAdapter(timeout_seconds=5.0).submit(_target(base_url), payload)
    assert not result.success
    assert result.terminal
    assert result.error is not None and "address" in result.error.lower()


def test_submit_rejects_a_duplicate_po_for_the_same_customer(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, _ = mock_netsuite
    adapter = NetSuiteAdapter(timeout_seconds=5.0)
    target = _target(base_url)
    first = dict(_order_payload(), order_id="ord_e2e_dup_1", client_reference="PO-dup-1")
    assert adapter.submit(target, first).success

    second = dict(_order_payload(), order_id="ord_e2e_dup_2", client_reference="PO-dup-1")
    result = adapter.submit(target, second)
    assert not result.success
    assert result.terminal
    assert result.error is not None and "already exists" in result.error.lower()


def test_a_bad_signature_is_rejected(mock_netsuite: tuple[str, MockNetSuiteState]) -> None:
    """Proves the mock really verifies TBA signatures: a wrong token secret -> auth fails,
    so submit fails terminally rather than silently succeeding."""
    base_url, _ = mock_netsuite
    target = ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": "WRONG"}),
    )
    result = NetSuiteAdapter(timeout_seconds=5.0).submit(target, _order_payload())
    assert not result.success
    assert result.terminal


def test_submit_finds_record_id_when_proxy_lowercases_location_header() -> None:
    """A reverse proxy between us and the ERP (e.g. a Container App's ingress) may re-case
    header names in transit - HTTP header names are case-insensitive, but `dict(response.
    headers)` freezes whatever case arrives on the wire. Caught in staging: every submit_order
    through the cloud MCP server failed with "NetSuite returned no record id" because the
    adapter looked up `headers.get("Location")` (capital L) against a response that had
    arrived as `location` (lowercase) - the create had actually succeeded."""
    import email.message
    from unittest.mock import MagicMock, patch

    def fake_urlopen(request: object, timeout: float) -> MagicMock:
        response = MagicMock()
        response.__enter__.return_value = response
        if request.get_method() == "POST" and request.full_url.endswith("/suiteql"):
            # item-id lookup the adapter does before building the create payload
            response.status = 200
            response.headers = email.message.Message()
            response.read.return_value = json.dumps({"items": [{"id": "201"}]}).encode()
        else:
            # the create itself: 204 + Location, same as a real NetSuite - but with the
            # header name re-cased the way a reverse proxy in front of the ERP might.
            response.status = 204
            response.headers = email.message.Message()
            response.headers["location"] = "/services/rest/record/v1/salesOrder/999"
            response.read.return_value = b""
        return response

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        target = ErpTarget(
            erp_type="NETSUITE",
            base_url="https://irrelevant.example.com",
            credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
            secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
        )
        result = NetSuiteAdapter(timeout_seconds=5.0).submit(target, _order_payload())

    assert result.success
    assert result.erp_order_id == "999"


def test_fetch_order_reads_an_existing_orders_current_lines(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    """fetch_order (value reconciliation, ADR-0027) reads a known order's current lines."""
    base_url, state = mock_netsuite
    adapter = NetSuiteAdapter(timeout_seconds=5.0)
    # PO-10492 is seeded with ANVIL x2 @19.99 and SPRING x5 @4.50.
    seeded = state.find_by_external_id("PO-10492")
    assert seeded is not None
    order = adapter.fetch_order(_target(base_url), seeded.internal_id)
    assert order is not None
    by_key = {line.product_key: line for line in order.lines}
    assert by_key["ANVIL"].quantity == "2"
    assert by_key["ANVIL"].unit_price == "19.99"
    assert adapter.fetch_order(_target(base_url), "999999") is None
