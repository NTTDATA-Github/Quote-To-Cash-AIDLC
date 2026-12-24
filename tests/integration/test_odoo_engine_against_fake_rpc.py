"""Parity proof for the Odoo `Profile`, mirroring the hand-written `OdooAdapter`'s own unit
tests' scenarios one-for-one (that adapter and its tests are since deleted, BE-15) — but
since Odoo (unlike NetSuite/SAP) has no offline mock server, the seam faked here is the
JSON-RPC HTTP call itself (`urllib.request.urlopen`), the same depth the original tests faked
at (`_execute`) one level up. A canned-response dispatcher plays the part of a live Odoo:
each test asserts on exactly the `model`/`method`/`args` the engine sent, the same way the
original tests' `fake_execute` did.
"""

from __future__ import annotations

import json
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

_TARGET = ErpTarget(
    erp_type="ODOO",
    base_url="http://odoo",
    credentials={"database": "odoo", "username": "admin"},
    secret="x",
)


class _Table:
    """A model's full row set — `search_read` filters it by the domain actually sent
    (`=`, `!=`, `in`; many2one fields compare by id), `read` filters it by the id list
    sent — unlike a canned response, this actually proves the engine's domain is right,
    not just that it called the right model/method."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows


def _field_value(row: dict[str, Any], field: str) -> Any:
    value = row.get(field)
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], int):
        return value[0]  # many2one wire format [id, display_name] — compare by id
    return value


def _matches(row: dict[str, Any], condition: list[Any]) -> bool:
    field, op, want = condition
    have = _field_value(row, field)
    if op == "=":
        return have == want
    if op == "!=":
        return bool(have) if want is False else have != want
    if op == "in":
        return have in want
    raise ValueError(f"unsupported domain operator {op!r}")


class _FakeOdoo:
    """Dispatches by (model, method); `calls` records every `execute_kw` in order."""

    def __init__(self, handlers: dict[tuple[str, str], Any]) -> None:
        self.handlers = handlers
        self.calls: list[tuple[str, str, list, dict]] = []

    def __call__(self, request, timeout=None):
        payload = json.loads(request.data)
        params = payload["params"]
        service, args = params["service"], params["args"]
        if service == "common":
            result: Any = 1  # uid
        else:
            _db, _uid, _secret, model, action, *rest = args
            positional = rest[0] if rest else []
            kwargs = rest[1] if len(rest) > 1 else {}
            self.calls.append((model, action, positional, kwargs))
            handler = self.handlers.get((model, action))
            if handler is None:
                raise AssertionError(f"unexpected call: {model}.{action} {positional} {kwargs}")
            if isinstance(handler, _Table):
                if action == "search_read":
                    domain = positional[0] if positional else []
                    matched = [r for r in handler.rows if all(_matches(r, c) for c in domain)]
                elif action == "read":
                    ids = positional[0] if positional else []
                    matched = [r for r in handler.rows if r.get("id") in ids]
                else:
                    raise AssertionError(f"_Table doesn't support {action}")
                # Real Odoo returns only "id" plus the fields actually requested — proves the
                # engine's own extract doesn't silently rely on a field it never asked for.
                fields = kwargs.get("fields")
                result = (
                    matched
                    if fields is None
                    else [{"id": r.get("id"), **{f: r.get(f) for f in fields}} for r in matched]
                )
            else:
                result = handler(positional, kwargs) if callable(handler) else handler
        return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": result})


class _FakeResponse:
    def __init__(self, body: dict[str, Any]) -> None:
        self._body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self._body


def _adapter() -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "ODOO",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),
        timeout_seconds=5.0,
    )


def test_submit_is_idempotent_on_platform_order_id() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): [{"name": "S00099"}]})
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET, {"order_id": "ord_123", "erp_customer_id": "5", "lines": []}
        )
    assert result.success
    assert result.erp_order_id == "S00099"
    assert fake.calls == [
        (
            "sale.order",
            "search_read",
            [[["client_order_ref", "=", "ord_123"]]],
            {"fields": ["name"], "limit": 1},
        ),
    ]


def test_submit_creates_as_the_erp_customer_without_name_lookup() -> None:
    created: dict[str, Any] = {}

    def on_create(positional, kwargs):
        created.update(positional[0])
        return 42

    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("sale.order", "create"): on_create,
            ("sale.order", "read"): [{"name": "S00001"}],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "ord_2",
                "erp_customer_id": "5",
                "lines": [{"product_key": "ANVIL", "quantity": 2}],
            },
        )
    assert result.success
    assert result.erp_order_id == "S00001"
    assert created["partner_id"] == 5
    assert created["client_order_ref"] == "ord_2"
    assert created["order_line"][0][2]["product_id"] == 7


def test_submit_falls_back_to_the_created_id_when_the_read_back_is_empty() -> None:
    """The record was created (we have its id) but the immediate read-back returned
    nothing — must still report success, not "accepted but no order id"."""
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("sale.order", "create"): 42,
            ("sale.order", "read"): [],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "ord_6",
                "erp_customer_id": "5",
                "lines": [{"product_key": "ANVIL", "quantity": 1}],
            },
        )
    assert result.success
    assert result.erp_order_id == "42"


def test_submit_fails_closed_without_an_erp_customer_id() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): []})
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET, {"order_id": "ord_x", "lines": [{"product_key": "ANVIL", "quantity": 1}]}
        )
    assert not result.success
    assert result.terminal
    assert fake.calls == [
        (
            "sale.order",
            "search_read",
            [[["client_order_ref", "=", "ord_x"]]],
            {"fields": ["name"], "limit": 1},
        )
    ]


def test_submit_resolves_price_uom_and_tax_onto_the_order_line() -> None:
    sent: dict[str, Any] = {}

    def on_create(positional, kwargs):
        sent.update(positional[0]["order_line"][0][2])
        return 42

    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("uom.uom", "search"): [3],
            ("account.tax", "search"): [9],
            ("sale.order", "create"): on_create,
            ("sale.order", "read"): [{"name": "S00001"}],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "ord_4",
                "erp_customer_id": "5",
                "lines": [
                    {
                        "product_key": "ANVIL",
                        "quantity": 2,
                        "unit_of_measure": "EA",
                        "unit_price": {"amount": "19.99", "currency": "USD"},
                        "line_discount": {"amount": "2.00", "currency": "USD"},
                        "tax_rates": [{"code": "VAT", "rate": "0.20", "inclusive": False}],
                    }
                ],
            },
        )
    assert result.success
    assert sent["price_unit"] == 17.99
    assert sent["product_uom"] == 3
    assert sent["tax_id"] == [[6, 0, [9]]]
    assert ("uom.uom", "search", [[["name", "=", "EA"]]], {"limit": 1}) in fake.calls
    assert ("account.tax", "search", [[["name", "=", "VAT"]]], {"limit": 1}) in fake.calls


def test_submit_omits_uom_and_tax_when_no_odoo_match_instead_of_failing() -> None:
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [7],
            ("uom.uom", "search"): [],
            ("account.tax", "search"): [],
            ("sale.order", "create"): 42,
            ("sale.order", "read"): [{"name": "S00001"}],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "ord_5",
                "erp_customer_id": "5",
                "lines": [
                    {
                        "product_key": "ANVIL",
                        "quantity": 1,
                        "unit_of_measure": "BOX",
                        "tax_rates": [{"code": "UNKNOWN-TAX", "rate": "0.20", "inclusive": False}],
                    }
                ],
            },
        )
    assert result.success


def test_submit_fails_closed_on_unknown_product_not_silent_auto_create() -> None:
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): [],
            ("product.product", "search"): [],
        }
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "ord_3",
                "erp_customer_id": "5",
                "lines": [{"product_key": "TYPO-SKU", "quantity": 1}],
            },
        )
    assert not result.success
    assert result.terminal
    assert "TYPO-SKU" in (result.error or "")


def test_fetch_status_returns_state_and_invoice_status() -> None:
    fake = _FakeOdoo(
        {("sale.order", "search_read"): [{"state": "sale", "invoice_status": "invoiced"}]}
    )
    with patch("urllib.request.urlopen", fake):
        fields = _adapter().fetch_status(_TARGET, "S00001")
    assert fields == {"state": "sale", "invoice_status": "invoiced"}


def test_fetch_status_treats_falsy_odoo_fields_as_empty_not_the_string_false() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): [{"state": "draft", "invoice_status": False}]})
    with patch("urllib.request.urlopen", fake):
        fields = _adapter().fetch_status(_TARGET, "S00001")
    assert fields == {"state": "draft", "invoice_status": ""}


def test_fetch_status_returns_none_when_order_not_found() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): []})
    with patch("urllib.request.urlopen", fake):
        assert _adapter().fetch_status(_TARGET, "S00999") is None


def test_fetch_partner_orders_joins_lines_and_product_codes() -> None:
    """Includes noise a correct server-side domain must filter out: another partner's
    order, a section line (no product), and a line whose product was deleted (`product_id:
    false`) — proving the domains the engine actually sent, not just the model/method."""
    fake = _FakeOdoo(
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
                    {
                        "id": 2,
                        "name": "S00002",
                        "partner_id": [6, "Other"],
                        "client_order_ref": False,
                        "currency_id": [2, "USD"],
                        "company_id": [3, "Main"],
                    },
                ]
            ),
            ("sale.order.line", "search_read"): _Table(
                [
                    {
                        "order_id": [1, "S00001"],
                        "product_id": [4, "Anvil"],
                        "product_uom_qty": 2,
                        "price_unit": 19.99,
                        "display_type": False,
                    },
                    {
                        "order_id": [1, "S00001"],
                        "product_id": False,
                        "display_type": "line_section",
                        "product_uom_qty": 0,
                    },
                    {
                        "order_id": [2, "S00002"],
                        "product_id": [4, "Anvil"],
                        "product_uom_qty": 9,
                        "price_unit": 1.0,
                        "display_type": False,
                    },
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake):
        orders = _adapter().fetch_partner_orders(_TARGET, "5")
    assert len(orders) == 1
    assert orders[0].erp_order_id == "S00001"
    assert orders[0].client_reference == "S00001"
    assert len(orders[0].lines) == 1
    assert orders[0].lines[0].product_key == "ANVIL"
    assert orders[0].lines[0].currency == "USD"


def test_fetch_shipments_reads_done_pickings() -> None:
    """Noise: a picking that isn't done yet, and a cancelled move on the real picking —
    both must be excluded by the domains, not just filtered after the fact in Python."""
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): _Table(
                [{"id": 1, "name": "S00001", "picking_ids": [9, 10]}]
            ),
            ("stock.picking", "search_read"): _Table(
                [
                    {"id": 9, "name": "WH/OUT/00009", "state": "done", "move_ids": [30]},
                    {"id": 10, "name": "WH/OUT/00010", "state": "assigned", "move_ids": [31]},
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
                    {
                        "id": 32,
                        "picking_id": [9, "WH/OUT/00009"],
                        "product_id": [4, "Anvil"],
                        "quantity": 1,
                        "state": "cancel",
                    },
                    {
                        "id": 31,
                        "picking_id": [10, "WH/OUT/00010"],
                        "product_id": [4, "Anvil"],
                        "quantity": 5,
                        "state": "done",
                    },
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake):
        shipments = _adapter().fetch_shipments(_TARGET, "S00001")
    assert len(shipments) == 1
    assert shipments[0].erp_shipment_id == "9"
    assert shipments[0].proof_of_delivery == "WH/OUT/00009"
    assert len(shipments[0].lines) == 1
    assert shipments[0].lines[0].product_key == "ANVIL"
    assert shipments[0].lines[0].quantity == "2"


def test_fetch_invoices_reads_posted_customer_invoices() -> None:
    """Noise: a credit note and a draft invoice on the same order, and a section line on
    the real invoice — all excluded by the domains the engine sends, not client-side."""
    fake = _FakeOdoo(
        {
            ("sale.order", "search_read"): _Table(
                [{"id": 1, "name": "S00001", "invoice_ids": [12, 13, 14]}]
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
                    {
                        "id": 13,
                        "name": "RINV/2024/00013",
                        "state": "posted",
                        "move_type": "out_refund",
                        "invoice_line_ids": [8],
                    },
                    {
                        "id": 14,
                        "name": "INV/2024/00014",
                        "state": "draft",
                        "move_type": "out_invoice",
                        "invoice_line_ids": [9],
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
                    {
                        "move_id": [12, "INV/2024/00012"],
                        "product_id": False,
                        "display_type": "line_section",
                        "quantity": 0,
                    },
                    {
                        "move_id": [13, "RINV/2024/00013"],
                        "product_id": [4, "Anvil"],
                        "quantity": 1,
                        "display_type": False,
                    },
                    {
                        "move_id": [14, "INV/2024/00014"],
                        "product_id": [4, "Anvil"],
                        "quantity": 1,
                        "display_type": False,
                    },
                ]
            ),
            ("product.product", "read"): _Table([{"id": 4, "default_code": "ANVIL"}]),
        }
    )
    with patch("urllib.request.urlopen", fake):
        invoices = _adapter().fetch_invoices(_TARGET, "S00001")
    assert len(invoices) == 1
    assert invoices[0].erp_invoice_id == "12"
    assert invoices[0].number == "INV/2024/00012"
    assert len(invoices[0].lines) == 1
    assert invoices[0].lines[0].product_key == "ANVIL"
    assert invoices[0].lines[0].quantity == "3"


def test_cancel_succeeds_when_order_exists() -> None:
    fake = _FakeOdoo(
        {("sale.order", "search_read"): [{"id": 7}], ("sale.order", "action_cancel"): True}
    )
    with patch("urllib.request.urlopen", fake):
        result = _adapter().cancel(_TARGET, "S00001")
    assert result.success
    assert fake.calls[-1] == ("sale.order", "action_cancel", [[7]], {})


def test_cancel_fails_when_order_does_not_exist() -> None:
    fake = _FakeOdoo({("sale.order", "search_read"): []})
    with patch("urllib.request.urlopen", fake):
        result = _adapter().cancel(_TARGET, "S00999")
    assert not result.success
    assert result.terminal
    assert "not found" in (result.error or "")
    assert fake.calls == [
        ("sale.order", "search_read", [[["name", "=", "S00999"]]], {"fields": ["id"], "limit": 1})
    ]


def _access_denied_response() -> _FakeResponse:
    return _FakeResponse(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "error": {
                "message": "Odoo Server Error",
                "data": {"name": "odoo.exceptions.AccessDenied", "message": "Session expired"},
            },
        }
    )


def test_cached_uid_rejected_with_access_denied_is_evicted_and_retried() -> None:
    """Odoo restarted (or cleared its session store) since the uid was cached — the
    first `execute_kw` with the stale uid must be retried once with a FRESH login (a
    different uid, proving a real re-authentication happened, not a reuse of the same
    stale value), not turned into a terminal order rejection."""
    execute_calls: list[int] = []  # uid used, per execute_kw call

    def fake(request: Any, timeout: float | None = None) -> _FakeResponse:
        payload = json.loads(request.data)
        params = payload["params"]
        if params["service"] == "common":
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": 8})  # the fresh login's uid
        _db, uid, _secret, model, _action, *_rest = params["args"]
        execute_calls.append(uid)
        if uid == 7:  # the stale cached uid — always denied
            return _access_denied_response()
        return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": [{"id": 1, "name": model}]})

    sender = OdooJsonRpcSender()
    cache_key = ("http://odoo", "odoo", "admin", "x")
    sender._uid_cache[cache_key] = 7  # a stale cached uid
    with patch("urllib.request.urlopen", fake):
        result = sender.call(
            target=_TARGET,
            base_url="http://odoo",
            model="sale.order",
            action="read",
            args=[[[1]], ["name"]],
            timeout=5.0,
        )
    assert result == [{"id": 1, "name": "sale.order"}]
    assert execute_calls == [7, 8]  # rejected with the stale uid, retried with the fresh one
    assert sender._uid_cache[cache_key] == 8  # the evicted uid was replaced, not just dropped


def test_submit_returns_terminal_when_the_retry_is_also_denied() -> None:
    """Every call denied (e.g. the account itself was deactivated) — `submit()` must
    still return a clean terminal failure, not propagate an uncaught exception."""

    def always_denied(request: Any, timeout: float | None = None) -> _FakeResponse:
        payload = json.loads(request.data)
        if payload["params"]["service"] == "common":
            return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": 1})
        return _access_denied_response()

    with patch("urllib.request.urlopen", always_denied):
        result = _adapter().submit(
            _TARGET,
            {
                "order_id": "x",
                "erp_customer_id": "5",
                "lines": [{"product_key": "ANVIL", "quantity": 1}],
            },
        )
    assert result.success is False
    assert result.terminal is True
    assert "Session expired" in (result.error or "")


def test_connection_succeeds_and_fails() -> None:
    ok = _FakeOdoo({})
    with patch("urllib.request.urlopen", ok):
        assert _adapter().test_connection(_TARGET) is None

    def bad_auth(request, timeout=None):
        return _FakeResponse({"jsonrpc": "2.0", "id": 1, "result": False})

    with patch("urllib.request.urlopen", bad_auth):
        error = _adapter().test_connection(_TARGET)
    assert error is not None and "authentication failed" in error
