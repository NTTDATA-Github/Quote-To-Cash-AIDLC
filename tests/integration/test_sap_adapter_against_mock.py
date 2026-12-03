"""The read-only SapAdapter driven against the faithful in-process mock SAP over real
Basic-auth OData on a loopback ephemeral port.

Like the NetSuite adapter test, this exercises the whole read path a live SAP would take
(Basic auth, the `/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder(+Item)` URL shapes,
the `{"d": {"results": [...]}}` envelope) — the only difference between this and a real SAP
is `base_url` + the resolved secret. Pure stdlib + loopback, so it runs in the offline gate.
"""

from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest
from scripts.mock_sap import make_handler, seed_default
from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.infrastructure.sap_adapter import SapAdapter

if TYPE_CHECKING:
    from collections.abc import Iterator

_USERNAME = "demo"
_PASSWORD = "demo-password"
_PARTNER = "0001000001"  # the SoldToParty every seeded order uses


@pytest.fixture
def sap_base_url() -> Iterator[str]:
    state = seed_default()
    handler = make_handler(state, username=_USERNAME, password=_PASSWORD, webhook_url="")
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


def _target(base_url: str, *, secret: str = _PASSWORD) -> ErpTarget:
    return ErpTarget(
        erp_type="SAP", base_url=base_url, credentials={"username": _USERNAME}, secret=secret
    )


def test_fetch_partner_orders_reads_the_seeded_orders(sap_base_url: str) -> None:
    orders = SapAdapter().fetch_partner_orders(_target(sap_base_url), _PARTNER)
    assert len(orders) == 10  # mock seeds 10, all for this SoldToParty
    first = orders[0]
    assert first.erp_order_id == "0000090001"
    assert first.lines and first.lines[0].product_key.startswith("MAT-")


def test_fetch_status_decodes_the_sd_process_status(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    opening = SapAdapter().fetch_status(target, "0000090001")  # seeded OPEN -> A
    assert opening == {"status": "A", "status_text": "Not Processed"}
    completed = SapAdapter().fetch_status(target, "0000090009")  # seeded COMPLETED -> C
    assert completed == {"status": "C", "status_text": "Completed"}


def test_fetch_status_of_unknown_order_is_none(sap_base_url: str) -> None:
    assert SapAdapter().fetch_status(_target(sap_base_url), "9999999999") is None


def test_shipments_and_invoices_are_empty(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    assert SapAdapter().fetch_shipments(target, "0000090001") == []
    assert SapAdapter().fetch_invoices(target, "0000090001") == []


def test_submit_and_cancel_are_read_only(sap_base_url: str) -> None:
    adapter = SapAdapter()
    target = _target(sap_base_url)
    submit = adapter.submit(target, {"erp_customer_id": _PARTNER, "lines": []})
    assert submit.success is False
    assert submit.terminal is True
    assert "read-only" in (submit.error or "")
    cancel = adapter.cancel(target, "0000090001")
    assert cancel.success is False
    assert cancel.terminal is True


def test_bad_password_yields_no_rows(sap_base_url: str) -> None:
    # A wrong password -> 401 -> terminal error, swallowed by the read methods as "no data".
    orders = SapAdapter().fetch_partner_orders(_target(sap_base_url, secret="wrong"), _PARTNER)
    assert orders == []
