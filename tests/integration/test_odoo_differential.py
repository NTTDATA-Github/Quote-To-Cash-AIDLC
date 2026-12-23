"""Differential proof: the hand-written `OdooAdapter` and the config-driven
`ConfigEngineAdapter` driven by the SAME fake JSON-RPC transport and the SAME seed data,
asserting their results agree. This is the closest thing to a live Odoo we have (there is
no offline mock server for Odoo, unlike NetSuite/SAP) — it catches a behavior divergence
that a scenario test written against only one adapter's own idea of "correct" would miss.

Where the two adapters genuinely use a different RPC shape to reach the same answer (noted
per scenario below), only the *results* are compared, not the raw calls.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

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
from src.modules.integration.erp.infrastructure.odoo_adapter import OdooAdapter

from tests.integration.test_odoo_engine_against_fake_rpc import _FakeOdoo, _Table

_TARGET = ErpTarget(
    erp_type="ODOO",
    base_url="http://odoo",
    credentials={"database": "odoo", "username": "admin"},
    secret="x",
)


def _engine() -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "ODOO",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
        timeout_seconds=5.0,
    )


def _old() -> OdooAdapter:
    return OdooAdapter(timeout_seconds=5.0)


class _Resp:
    def __init__(self, body: dict[str, Any]) -> None:
        import json as _json

        self._body = _json.dumps(body).encode()

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


def _auth_then(second_call: Any) -> Any:
    """Authenticate succeeds (uid=1); the SECOND urlopen call (the real `execute_kw`)
    triggers `second_call`, which may return a response or raise."""
    calls = {"n": 0}

    def fake(request: Any, timeout: float | None = None) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            return _Resp({"jsonrpc": "2.0", "id": 1, "result": 1})
        return second_call()

    return fake


def _http_error(status: int) -> Any:
    import io
    import urllib.error

    def raise_it() -> Any:
        raise urllib.error.HTTPError("http://odoo/jsonrpc", status, "err", {}, io.BytesIO(b""))

    return raise_it


def _jsonrpc_error(message: str) -> Any:
    def respond() -> Any:
        return _Resp({"jsonrpc": "2.0", "id": 1, "error": {"message": message}})

    return respond


def _timeout() -> Any:
    def raise_it() -> Any:
        raise TimeoutError("timed out")

    return raise_it


def _rich_payload(order_id: str) -> dict[str, Any]:
    """Two lines, a fractional quantity, a per-unit discount, a unit of measure, taxes,
    a client reference, and one line with no price at all — the shapes
    `build_sale_order_lines`/`normalize_order_lines` actually branch on."""
    return {
        "order_id": order_id,
        "client_reference": f"PO-{order_id}",
        "erp_customer_id": "5",
        "lines": [
            {
                "product_key": "ANVIL",
                "quantity": 2.5,
                "unit_of_measure": "Dozens",
                "unit_price": {"amount": "19.99", "currency": "USD"},
                "line_discount": {"amount": "2.00", "currency": "USD"},
                "tax_rates": [{"code": "VAT20", "rate": "0.20", "inclusive": False}],
            },
            {"product_key": "SPRING", "quantity": 5},
        ],
    }


def test_submit_success_sends_the_same_create_values() -> None:
    """Separate fakes and separate mutable payload copies per adapter — a shared fake
    would make the second submit hit the first's `client_order_ref` idempotency check
    and never reach `create` at all."""

    def handlers() -> dict[tuple[str, str], Any]:
        return {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("uom.uom", "search"): [12],
            ("account.tax", "search"): [55],
            ("sale.order", "create"): 42,
            ("sale.order", "read"): [{"id": 42, "name": "S00042"}],
        }

    fake_old, fake_new = _FakeOdoo(handlers()), _FakeOdoo(handlers())
    with patch("urllib.request.urlopen", fake_old):
        old_result = _old().submit(_TARGET, _rich_payload("ord_rich"))
    with patch("urllib.request.urlopen", fake_new):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_rich"))
    assert old_result.success == new_result.success is True
    assert old_result.erp_order_id == new_result.erp_order_id == "S00042"
    # Same order id on separate fakes, so the full call sequence must match too — not
    # just the final `create` values: this also proves the product/uom/tax searches
    # looked up the right codes, which the canned `[7]`/`[12]`/`[55]` results would
    # otherwise hide.
    assert fake_old.calls == fake_new.calls

    old_create = next(c for c in fake_old.calls if c[:2] == ("sale.order", "create"))
    old_vals = old_create[2][0]
    assert old_vals["partner_id"] == 5


def test_submit_fails_closed_without_customer_id_matches() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): []})
    payload = {"order_id": "ord_2", "lines": [{"product_key": "ANVIL", "quantity": 1}]}
    with patch("urllib.request.urlopen", fake):
        old_result = _old().submit(_TARGET, dict(payload))
    with patch("urllib.request.urlopen", fake):
        new_result = _engine().submit(_TARGET, dict(payload))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error


def test_submit_fails_closed_on_unknown_product_matches() -> None:
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [],
        }
    )
    payload = {
        "order_id": "ord_3",
        "erp_customer_id": "5",
        "lines": [{"product_key": "GHOST", "quantity": 1}],
    }
    with patch("urllib.request.urlopen", fake):
        old_result = _old().submit(_TARGET, dict(payload))
    with patch("urllib.request.urlopen", fake):
        new_result = _engine().submit(_TARGET, dict(payload))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error


def test_fetch_status_found_matches_including_calls() -> None:
    """Same RPC shape in both adapters (one `sale.order.search_read`), so the calls
    themselves — not just the results — must agree."""
    fake_old = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"state": "sale", "invoice_status": "invoiced"}],
        }
    )
    fake_new = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"state": "sale", "invoice_status": "invoiced"}],
        }
    )
    with patch("urllib.request.urlopen", fake_old):
        old_result = _old().fetch_status(_TARGET, "S00001")
    with patch("urllib.request.urlopen", fake_new):
        new_result = _engine().fetch_status(_TARGET, "S00001")
    assert old_result == new_result == {"state": "sale", "invoice_status": "invoiced"}
    assert fake_old.calls == fake_new.calls


def test_fetch_status_not_found_matches() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): []})
    with patch("urllib.request.urlopen", fake):
        old_result = _old().fetch_status(_TARGET, "S00999")
    with patch("urllib.request.urlopen", fake):
        new_result = _engine().fetch_status(_TARGET, "S00999")
    assert old_result == new_result is None


def test_fetch_status_and_cancel_http_500_match() -> None:
    """Status polling and the sweeper call `fetch_status`/`cancel` directly, with no
    prior idempotency check — an error here must come back the same way (swallowed to
    `None`/terminal=False) for both adapters, not escape as an exception one adapter's
    caller doesn't know how to catch."""
    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        assert _old().fetch_status(_TARGET, "S00001") is None
    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        assert _engine().fetch_status(_TARGET, "S00001") is None

    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        old_cancel = _old().cancel(_TARGET, "S00001")
    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        new_cancel = _engine().cancel(_TARGET, "S00001")
    assert old_cancel.success == new_cancel.success is False
    assert old_cancel.terminal == new_cancel.terminal is False


def test_cancel_not_found_matches_including_calls() -> None:
    fake_old = _FakeOdoo({("sale.order", "search_read"): []})
    fake_new = _FakeOdoo({("sale.order", "search_read"): []})
    with patch("urllib.request.urlopen", fake_old):
        old_result = _old().cancel(_TARGET, "S00999")
    with patch("urllib.request.urlopen", fake_new):
        new_result = _engine().cancel(_TARGET, "S00999")
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error == "order not found"
    assert fake_old.calls == fake_new.calls


def test_cancel_success_matches_including_calls() -> None:
    fake_old = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"id": 7}],
            ("sale.order", "action_cancel"): True,
        }
    )
    fake_new = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"id": 7}],
            ("sale.order", "action_cancel"): True,
        }
    )
    with patch("urllib.request.urlopen", fake_old):
        old_result = _old().cancel(_TARGET, "S00001")
    with patch("urllib.request.urlopen", fake_new):
        new_result = _engine().cancel(_TARGET, "S00001")
    assert old_result.success == new_result.success is True
    assert fake_old.calls == fake_new.calls


def test_connection_failure_matches() -> None:
    """`common.authenticate` returning a falsy uid (wrong password) — both adapters must
    report it as a failed connection, not raise."""
    import json as _json

    class _NoUidResponse:
        def __init__(self) -> None:
            self._body = _json.dumps({"jsonrpc": "2.0", "id": 1, "result": False}).encode()

        def __enter__(self) -> _NoUidResponse:
            return self

        def __exit__(self, *exc: object) -> bool:
            return False

        def read(self) -> bytes:
            return self._body

    def auth_fails(request: Any, timeout: float | None = None) -> _NoUidResponse:
        return _NoUidResponse()

    with patch("urllib.request.urlopen", auth_fails):
        old_result = _old().test_connection(_TARGET)
    with patch("urllib.request.urlopen", auth_fails):
        new_result = _engine().test_connection(_TARGET)
    assert old_result is not None and new_result is not None
    assert "authentication failed" in old_result
    assert "authentication failed" in new_result


def test_http_400_is_terminal_for_both() -> None:
    with patch("urllib.request.urlopen", _auth_then(_http_error(400))):
        old_result = _old().submit(_TARGET, _rich_payload("ord_400_old"))
    with patch("urllib.request.urlopen", _auth_then(_http_error(400))):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_400_new"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error == "HTTP 400"


def test_http_429_is_terminal_for_both() -> None:
    """Odoo has no 429 => transient carve-out like NetSuite's — `500 <= code < 600` is
    the only transient range in the original adapter, so 429 is terminal for Odoo."""
    with patch("urllib.request.urlopen", _auth_then(_http_error(429))):
        old_result = _old().submit(_TARGET, _rich_payload("ord_429_old"))
    with patch("urllib.request.urlopen", _auth_then(_http_error(429))):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_429_new"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error == "HTTP 429"


def test_http_500_is_transient_for_both() -> None:
    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        old_result = _old().submit(_TARGET, _rich_payload("ord_500_old"))
    with patch("urllib.request.urlopen", _auth_then(_http_error(500))):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_500_new"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is False
    assert old_result.error == new_result.error == "HTTP 500"


def test_a_timeout_is_transient_for_both() -> None:
    with patch("urllib.request.urlopen", _auth_then(_timeout())):
        old_result = _old().submit(_TARGET, _rich_payload("ord_timeout_old"))
    with patch("urllib.request.urlopen", _auth_then(_timeout())):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_timeout_new"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is False


def test_a_jsonrpc_validation_error_is_terminal_for_both() -> None:
    """Odoo reports most validation failures as a JSON-RPC `error` object in an HTTP 200
    response, not an HTTP error status — this is how a real "missing required field" or
    constraint violation actually arrives."""
    message = "ValidationError: A sales order needs a customer."
    with patch("urllib.request.urlopen", _auth_then(_jsonrpc_error(message))):
        old_result = _old().submit(_TARGET, _rich_payload("ord_val_old"))
    with patch("urllib.request.urlopen", _auth_then(_jsonrpc_error(message))):
        new_result = _engine().submit(_TARGET, _rich_payload("ord_val_new"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error == message


def test_fetch_partner_orders_results_match() -> None:
    """The two adapters reach the lines a different way — the original follows the
    order's own `order_line` id list with a `read`, the profile does a server-side
    `search_read` filtered by `order_id` — so only the final records are compared, not
    the raw calls."""
    order_line_table = _Table(
        [
            {
                "id": 100,
                "order_id": [1, "S00001"],
                "product_id": [4, "Anvil"],
                "product_uom_qty": 2,
                "price_unit": 19.99,
                "display_type": False,
            },
        ]
    )
    fake_old = _FakeOdoo(
        {
            ("sale.order", "search_read"): [
                {
                    "id": 1,
                    "name": "S00001",
                    "order_line": [100],
                    "client_order_ref": False,
                    "currency_id": [2, "USD"],
                    "company_id": [3, "Main"],
                },
            ],
            ("sale.order.line", "read"): order_line_table,
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    fake_new = _FakeOdoo(
        {
            ("sale.order", "search_read"): _Table(
                [
                    {
                        "id": 1,
                        "name": "S00001",
                        "partner_id": [5, "Acme"],
                        "client_order_ref": False,
                        "currency_id": [2, "USD"],
                        "company_id": [3, "Main"],
                    },
                ]
            ),
            ("sale.order.line", "search_read"): order_line_table,
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake_old):
        old_orders = _old().fetch_partner_orders(_TARGET, "5")
    with patch("urllib.request.urlopen", fake_new):
        new_orders = _engine().fetch_partner_orders(_TARGET, "5")
    assert old_orders == new_orders


def test_fetch_shipments_results_match() -> None:
    fake_old = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"id": 1, "picking_ids": [9]}],
            ("stock.picking", "read"): _Table(
                [{"id": 9, "name": "WH/OUT/00009", "state": "done", "move_ids": [30]}]
            ),
            ("stock.move", "read"): _Table(
                [
                    {"id": 30, "product_id": [4, "Anvil"], "quantity": 2, "state": "done"},
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    fake_new = _FakeOdoo(
        {
            ("sale.order", "search_read"): _Table(
                [{"id": 1, "name": "S00001", "picking_ids": [9]}]
            ),
            ("stock.picking", "search_read"): _Table(
                [
                    {"id": 9, "name": "WH/OUT/00009", "state": "done", "move_ids": [30]},
                ]
            ),
            ("stock.move", "search_read"): _Table(
                [
                    {
                        "id": 30,
                        "picking_id": [9, "WH/OUT/00009"],
                        "product_id": [4, "Anvil"],
                        "quantity": 2,
                        "state": "done",
                    },
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake_old):
        old_shipments = _old().fetch_shipments(_TARGET, "S00001")
    with patch("urllib.request.urlopen", fake_new):
        new_shipments = _engine().fetch_shipments(_TARGET, "S00001")
    assert old_shipments == new_shipments


def test_fetch_invoices_results_match() -> None:
    fake_old = _FakeOdoo(
        {
            ("sale.order", "search_read"): [{"id": 1, "invoice_ids": [12]}],
            ("account.move", "read"): _Table(
                [
                    {
                        "id": 12,
                        "name": "INV/2024/00012",
                        "state": "posted",
                        "move_type": "out_invoice",
                        "invoice_line_ids": [7],
                    },
                ]
            ),
            ("account.move.line", "read"): _Table(
                [
                    {"id": 7, "product_id": [4, "Anvil"], "quantity": 3, "display_type": False},
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    fake_new = _FakeOdoo(
        {
            ("sale.order", "search_read"): _Table(
                [{"id": 1, "name": "S00001", "invoice_ids": [12]}]
            ),
            ("account.move", "search_read"): _Table(
                [
                    {
                        "id": 12,
                        "name": "INV/2024/00012",
                        "state": "posted",
                        "move_type": "out_invoice",
                        "invoice_line_ids": [7],
                    },
                ]
            ),
            ("account.move.line", "search_read"): _Table(
                [
                    {
                        "move_id": [12, "INV/2024/00012"],
                        "product_id": [4, "Anvil"],
                        "quantity": 3,
                        "display_type": False,
                    },
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake_old):
        old_invoices = _old().fetch_invoices(_TARGET, "S00001")
    with patch("urllib.request.urlopen", fake_new):
        new_invoices = _engine().fetch_invoices(_TARGET, "S00001")
    assert old_invoices == new_invoices
