"""End-to-end parity proof: `ConfigEngineAdapter` running the built-in SAP `Profile` against
the same faithful in-process mock SAP used to prove the hand-written `SapAdapter`
(`tests/integration/test_sap_adapter_against_mock.py`) — same scenarios, same mock, so a
green run is direct evidence of wire-level parity, not just a matching Python API.

The mock ignores its own `$filter` and always returns every row, which is exactly the
scenario `ListExtract.pick_where` (client-side match) exists for — this profile sends a real
`$filter` (so a real SAP keeps working) and filters client-side too (so this mock does).
"""

from __future__ import annotations

import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest
from scripts.mock_sap import make_handler, seed_default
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

if TYPE_CHECKING:
    from collections.abc import Iterator

_USERNAME = "demo"
_PASSWORD = "demo-password"
_PARTNER = "0001000001"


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


def _adapter() -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "SAP",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
        timeout_seconds=5.0,
    )


def _target(base_url: str, *, secret: str = _PASSWORD) -> ErpTarget:
    return ErpTarget(
        erp_type="SAP", base_url=base_url, credentials={"username": _USERNAME}, secret=secret
    )


def test_fetch_partner_orders_reads_the_seeded_orders(sap_base_url: str) -> None:
    orders = _adapter().fetch_partner_orders(_target(sap_base_url), _PARTNER)
    assert len(orders) == 10
    first = orders[0]
    assert first.erp_order_id == "0000090001"
    assert first.lines and first.lines[0].product_key.startswith("MAT-")


def test_fetch_status_decodes_the_sd_process_status(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    adapter = _adapter()
    opening = adapter.fetch_status(target, "0000090001")  # seeded OPEN -> A
    assert opening == {"status": "A", "status_text": "Not Processed"}
    completed = adapter.fetch_status(target, "0000090009")  # seeded COMPLETED -> C
    assert completed == {"status": "C", "status_text": "Completed"}


def test_fetch_status_of_unknown_order_is_none(sap_base_url: str) -> None:
    assert _adapter().fetch_status(_target(sap_base_url), "9999999999") is None


def test_shipments_and_invoices_are_empty(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    adapter = _adapter()
    assert adapter.fetch_shipments(target, "0000090001") == []
    assert adapter.fetch_invoices(target, "0000090001") == []


def test_submit_and_cancel_are_read_only(sap_base_url: str) -> None:
    adapter = _adapter()
    target = _target(sap_base_url)
    submit = adapter.submit(target, {"erp_customer_id": _PARTNER, "lines": []})
    assert submit.success is False
    assert submit.terminal is True
    assert "read-only" in (submit.error or "")
    cancel = adapter.cancel(target, "0000090001")
    assert cancel.success is False
    assert cancel.terminal is True


def test_bad_password_yields_no_rows(sap_base_url: str) -> None:
    orders = _adapter().fetch_partner_orders(_target(sap_base_url, secret="wrong"), _PARTNER)
    assert orders == []


def test_sap_has_no_test_connection_or_fetch_order() -> None:
    """SAP has no `test_connection`/`fetch_order` on the real adapter either — a profile
    that doesn't define the operation must not bind the method (see composition.py's
    `getattr(adapter, "test_connection", None)` capability probe)."""
    adapter = _adapter()
    assert getattr(adapter, "test_connection", None) is None
    assert getattr(adapter, "fetch_order", None) is None
