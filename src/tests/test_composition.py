from __future__ import annotations

import json
import threading
from dataclasses import dataclass, replace
from decimal import Decimal
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from src.composition import _any_llm_provider_configured, _matched_lines, _native_erp_probe_for
from src.modules.sales.ordering.domain.models import OrderLine
from src.shared.config import get_settings


@dataclass
class _FakeOrder:
    lines: list[OrderLine]


@dataclass(frozen=True)
class _Item:
    product_key: str
    quantity: str


def _line(product_key: str, quantity: str, line_id: str) -> OrderLine:
    return OrderLine(
        product_key=product_key, quantity=Decimal(quantity), unit_of_measure="each", line_id=line_id
    )


def test_single_line_per_sku_behaves_as_before() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a")])

    matched = _matched_lines(order, [_Item("ANVIL", "5")], already_allocated={})

    assert matched == [{"line_id": "line_a", "quantity": "5"}]


def test_unknown_sku_is_skipped() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a")])

    matched = _matched_lines(order, [_Item("ROCKET", "1")], already_allocated={})

    assert matched == []


def test_two_lines_sharing_a_sku_split_a_single_shipment_in_line_order() -> None:
    """The bug: a backorder split into line_a (qty 5) and line_b (qty 3) of the same SKU
    used to send all 8 shipped units to line_a alone, since the old code matched by
    product_key and always took the first line. The fix must split 5/3 across both."""
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "8")], already_allocated={})

    assert matched == [
        {"line_id": "line_a", "quantity": "5"},
        {"line_id": "line_b", "quantity": "3"},
    ]


def test_partial_shipment_fills_the_first_line_before_touching_the_second() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "4")], already_allocated={})

    assert matched == [{"line_id": "line_a", "quantity": "4"}]


def test_already_allocated_quantity_from_a_prior_document_is_respected() -> None:
    """line_a (qty 5) already has 5 shipped from an earlier ERP document (tracked via
    order.shipped_qty_by_line, passed in as already_allocated) - a new document for the
    same SKU must skip straight to line_b instead of re-filling line_a past its own
    ordered quantity."""
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(
        order, [_Item("ANVIL", "3")], already_allocated={"line_a": Decimal("5")}
    )

    assert matched == [{"line_id": "line_b", "quantity": "3"}]


def test_overflow_past_every_matching_lines_ordered_quantity_lands_on_the_last_line() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "10")], already_allocated={})

    assert matched == [
        {"line_id": "line_a", "quantity": "5"},
        {"line_id": "line_b", "quantity": "5"},
    ]


def test_native_erp_probe_falls_back_to_generic_for_an_unregistered_erp_type() -> None:
    """SAP has no `test_connection` (its generic probe's static Basic auth already
    matches SAP's real auth) - the native probe must say "not mine", not invent one."""
    probe = _native_erp_probe_for(get_settings())

    assert probe("SAP", "https://sap.example.com", {}, "secret") is None


def test_native_erp_probe_proves_a_real_netsuite_signature_end_to_end() -> None:
    """Against the real mock, not a patched seam: a genuinely-signed request succeeds, a
    wrong secret genuinely 401s - proving NetSuite's "Test Connection" can now actually
    pass, not just that the plumbing returns something."""
    state = seed_default(MockNetSuiteState())
    handler = make_handler(state, consumer_secret="cs", token_secret="ts")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        base_url = f"http://{host}:{port}"
        credentials = {"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"}
        probe = _native_erp_probe_for(get_settings())

        ok = probe(
            "NETSUITE", base_url, credentials, '{"consumer_secret":"cs","token_secret":"ts"}'
        )
        assert ok is not None and ok.error is None

        wrong_secret = probe(
            "NETSUITE", base_url, credentials, '{"consumer_secret":"wrong","token_secret":"ts"}'
        )
        assert wrong_secret is not None and wrong_secret.error is not None
        assert "invalid login" in wrong_secret.error.lower()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_native_erp_probe_uses_odoos_real_authentication() -> None:
    probe = _native_erp_probe_for(get_settings())
    target_args = ("ODOO", "http://odoo", {"database": "odoo", "username": "admin"}, "secret")

    def fake_urlopen(request: object, *args: object, **kwargs: object) -> object:
        class _Resp:
            def __enter__(self) -> _Resp:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

            def read(self) -> bytes:
                return json.dumps({"jsonrpc": "2.0", "id": 1, "result": 1}).encode()

        return _Resp()

    with patch("urllib.request.urlopen", fake_urlopen):
        ok = probe(*target_args)
    assert ok is not None and ok.error is None

    def fake_urlopen_denied(request: object, *args: object, **kwargs: object) -> object:
        class _Resp:
            def __enter__(self) -> _Resp:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

            def read(self) -> bytes:
                return json.dumps({"jsonrpc": "2.0", "id": 1, "result": False}).encode()

        return _Resp()

    with patch("urllib.request.urlopen", fake_urlopen_denied):
        failed = probe(*target_args)
    assert failed is not None and failed.error is not None
    assert "authentication failed" in failed.error


def test_any_llm_provider_configured_false_with_nothing_set(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    settings = replace(
        get_settings(), mapping_llm_provider=None, llm_provider=None, foundry_endpoint=None
    )
    assert _any_llm_provider_configured(settings) is False


def test_any_llm_provider_configured_true_with_foundry_endpoint() -> None:
    settings = replace(get_settings(), foundry_endpoint="https://example.api.foundry.azure.com")
    assert _any_llm_provider_configured(settings) is True


def test_any_llm_provider_configured_true_with_anthropic_key_env(monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    settings = replace(
        get_settings(), mapping_llm_provider=None, llm_provider=None, foundry_endpoint=None
    )
    assert _any_llm_provider_configured(settings) is True
