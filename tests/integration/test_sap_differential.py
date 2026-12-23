"""Differential proof: the hand-written `SapAdapter` and the config-driven
`ConfigEngineAdapter`, reading from the SAME in-process mock SAP, must return the same
results — SAP is read-only (ADR-0026), so this is the whole surface that matters."""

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
from src.modules.integration.erp.infrastructure.sap_adapter import SapAdapter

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


def _engine() -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "SAP",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
        timeout_seconds=5.0,
    )


def _old() -> SapAdapter:
    return SapAdapter(timeout_seconds=5.0)


def _target(base_url: str) -> ErpTarget:
    return ErpTarget(
        erp_type="SAP", base_url=base_url, credentials={"username": _USERNAME}, secret=_PASSWORD
    )


def test_fetch_partner_orders_results_match(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    old_orders = _old().fetch_partner_orders(target, _PARTNER)
    new_orders = _engine().fetch_partner_orders(target, _PARTNER)
    assert len(old_orders) == len(new_orders) == 10
    assert old_orders == new_orders


def test_fetch_status_results_match(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    old_result = _old().fetch_status(target, "0000090001")
    new_result = _engine().fetch_status(target, "0000090001")
    assert old_result == new_result == {"status": "A", "status_text": "Not Processed"}


def test_fetch_status_unknown_order_matches(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    assert _old().fetch_status(target, "9999999999") is None
    assert _engine().fetch_status(target, "9999999999") is None


def test_status_terminality_matches_the_original_formula() -> None:
    """Same reasoning as the NetSuite differential: the mock has no way to inject a raw
    429/500 status, so the two terminality formulas are compared directly."""
    from src.modules.integration.erp.config_engine.domain.errors import classify_status
    from src.modules.integration.erp.config_engine.infrastructure.builtin_profiles import (
        BuiltinProfileRepository,
    )

    profile = BuiltinProfileRepository().get("SAP")
    for code in (400, 401, 403, 404, 429, 500, 502, 503):
        old_terminal = not (code == 429 or 500 <= code < 600)
        new_terminal = classify_status(profile.errors, code, None).terminal
        assert old_terminal == new_terminal, f"status {code}"


def test_submit_and_cancel_rejection_text_matches(sap_base_url: str) -> None:
    target = _target(sap_base_url)
    old_result = _old().submit(target, {"order_id": "x", "lines": []})
    new_result = _engine().submit(target, {"order_id": "x", "lines": []})
    assert old_result.success == new_result.success is False
    assert old_result.error == new_result.error
    assert old_result.terminal == new_result.terminal is True
