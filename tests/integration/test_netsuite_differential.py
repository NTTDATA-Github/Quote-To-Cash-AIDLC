"""Differential proof for NetSuite error text: the hand-written `NetSuiteAdapter` and the
config-driven `ConfigEngineAdapter`, submitting the SAME rejected order to the SAME mock
server, must land in the SAME `ConflictCategory` — because `categories.classify()` is a
lowercase-substring match on the error text, and that text now comes from the profile's
`missing_message`/`invalid_message` JSON, not from a Python f-string.
"""

from __future__ import annotations

import json
import threading
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from src.modules.integration.conflicts.domain.categories import ConflictCategory, classify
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
from src.modules.integration.erp.infrastructure.netsuite_adapter import NetSuiteAdapter

if TYPE_CHECKING:
    from collections.abc import Iterator

_CONSUMER_SECRET = "consumer-secret-value"
_TOKEN_SECRET = "token-secret-value"


def _start_mock_netsuite() -> Iterator[tuple[str, MockNetSuiteState]]:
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


@pytest.fixture
def mock_netsuite() -> Iterator[tuple[str, MockNetSuiteState]]:
    yield from _start_mock_netsuite()


@pytest.fixture
def second_mock_netsuite() -> Iterator[tuple[str, MockNetSuiteState]]:
    """A fresh, independent mock server+state — lets both adapters submit the exact
    same order_id/client_reference without one adapter's idempotency check seeing the
    other's order."""
    yield from _start_mock_netsuite()


def _engine(timeout_seconds: float = 5.0) -> ConfigEngineAdapter:
    return ConfigEngineAdapter(
        "NETSUITE",
        profiles=BuiltinProfileRepository(),
        sender=RestHttpSender(),
        jsonrpc=OdooJsonRpcSender(),  # unused by a REST_JSON profile
        timeout_seconds=timeout_seconds,
    )


def _old(timeout_seconds: float = 5.0) -> NetSuiteAdapter:
    return NetSuiteAdapter(timeout_seconds=timeout_seconds)


def _target(base_url: str) -> ErpTarget:
    return ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
    )


def _order_payload(order_id: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "order_id": order_id,
        "erp_customer_id": "101",
        "lines": [{"product_key": "ANVIL", "quantity": 2}],
    }
    payload.update(overrides)
    return payload


def test_duplicate_po_matches(
    mock_netsuite: tuple[str, MockNetSuiteState],
    second_mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    old_base, _ = mock_netsuite
    new_base, _ = second_mock_netsuite
    old_target, new_target = _target(old_base), _target(new_base)
    _old().submit(old_target, _order_payload("dup_1", client_reference="PO-dup"))
    old_result = _old().submit(old_target, _order_payload("dup_2", client_reference="PO-dup"))
    _engine().submit(new_target, _order_payload("dup_1", client_reference="PO-dup"))
    new_result = _engine().submit(new_target, _order_payload("dup_2", client_reference="PO-dup"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error
    old_category = classify("erp_rejected", old_result.error or "")
    new_category = classify("erp_rejected", new_result.error or "")
    assert old_category == new_category == ConflictCategory.DUPLICATE_ORDER


def test_credit_hold_matches(
    mock_netsuite: tuple[str, MockNetSuiteState],
    second_mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    old_base, old_state = mock_netsuite
    new_base, new_state = second_mock_netsuite
    old_state.on_hold.add("101")
    new_state.on_hold.add("101")
    old_result = _old().submit(_target(old_base), _order_payload("hold"))
    new_result = _engine().submit(_target(new_base), _order_payload("hold"))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error
    old_category = classify("erp_rejected", old_result.error or "")
    new_category = classify("erp_rejected", new_result.error or "")
    assert old_category == new_category == ConflictCategory.CUSTOMER_ON_HOLD


def test_bad_address_matches(
    mock_netsuite: tuple[str, MockNetSuiteState],
    second_mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    old_base, _ = mock_netsuite
    new_base, _ = second_mock_netsuite
    old_result = _old().submit(
        _target(old_base), _order_payload("addr", ship_to="Somewhere, Unknown")
    )
    new_result = _engine().submit(
        _target(new_base), _order_payload("addr", ship_to="Somewhere, Unknown")
    )
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error
    old_category = classify("erp_rejected", old_result.error or "")
    new_category = classify("erp_rejected", new_result.error or "")
    assert old_category == new_category == ConflictCategory.ADDRESS_PROBLEM


def _http_error_on_create(status: int, body: dict[str, Any]) -> Any:
    """The real mock server has no way to inject a raw 401/429/500/503 (it only ever
    returns 400 for a rejected create), so this drives BOTH real adapters against a fake
    transport instead. Both adapters still build and sign a real request; only the
    response is faked, so this exercises each adapter's own `_request`/error-
    classification code, not a copy of its formula. Only the final `salesOrder` POST
    (the create itself) raises the target status — every other call (the idempotency
    pre-check GET, the per-line item-resolution SuiteQL query) gets a normal response,
    so the failure is pinned to the create, not whichever request happens to run second."""
    import io
    import json as _json
    import urllib.error

    def fake(request: Any, timeout: float | None = None) -> Any:
        url = request.full_url
        if url.endswith("/salesOrder") and request.get_method() == "POST":
            raise urllib.error.HTTPError(
                url, status, "err", {}, io.BytesIO(_json.dumps(body).encode())
            )
        if "/salesOrder/eid:" in url:  # idempotency pre-check: not found, proceed
            raise urllib.error.HTTPError(url, 404, "not found", {}, io.BytesIO(b""))
        # SuiteQL item-resolution lookup: resolve "ANVIL" to a fixed internal id.
        return _Resp({"links": [], "count": 1, "items": [{"id": "201"}]})

    return fake


class _Resp:
    def __init__(self, body: dict[str, Any]) -> None:
        import json as _json

        self._body = _json.dumps(body).encode()
        self.status = 200
        self.headers = {}

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._body


@pytest.mark.parametrize(
    ("status", "expected_terminal"),
    [(400, True), (401, True), (404, True), (429, False), (500, False), (503, False)],
)
def test_submit_http_error_classification_matches(status: int, expected_terminal: bool) -> None:
    """A real rejection body carries both `o:errorDetails` and a generic `title` — the
    adapter's own message-extraction precedence (errorDetails wins) decides which text
    `categories.py` ends up matching against, so both must be present to prove it."""
    body = {
        "title": "A generic problem occurred.",
        "o:errorDetails": [
            {
                "detail": "The specific reason the ERP rejected this.",
                "o:errorCode": "SSS_INVALID_RQST",
            }
        ],
    }
    target = ErpTarget(
        erp_type="NETSUITE",
        base_url="http://netsuite.invalid",
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
    )
    payload = {
        "order_id": f"err_{status}",
        "erp_customer_id": "101",
        "lines": [{"product_key": "ANVIL", "quantity": 1}],
    }
    with patch("urllib.request.urlopen", _http_error_on_create(status, body)):
        old_result = _old().submit(target, dict(payload))
    with patch("urllib.request.urlopen", _http_error_on_create(status, body)):
        new_result = _engine().submit(target, dict(payload))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal == expected_terminal
    if status == 404:
        # KNOWN DIVERGENCE, not a bug: the old adapter's `_request` never raises on 404
        # (the same "not found, proceed" leniency the idempotency pre-check relies on),
        # so a 404 on the create itself falls through to a generic "no record id"
        # message, discarding the injected body. The engine has no such special case —
        # it extracts the real rejection text from the body regardless of status. Both
        # are terminal=True (checked above), so the submission-level outcome matches;
        # only the reported TEXT differs, and the engine's is arguably the better one.
        assert old_result.error == "salesOrder created but NetSuite returned no record id"
        assert new_result.error == "The specific reason the ERP rejected this."
        return
    assert old_result.error == new_result.error == "The specific reason the ERP rejected this."


def test_submit_sends_the_same_requests(
    mock_netsuite: tuple[str, MockNetSuiteState],
    second_mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    """Spies on every real wire call (each mock still does its own OAuth1 signature
    verification) and compares the FULL sequence of (method, path, body) each adapter
    sends for a richer order: two lines, a fractional quantity, a discount, a unit of
    measure, a tax code, a ship-to override and a client reference — including the
    per-line SuiteQL item/unit/tax lookups, not just the final `salesOrder` create.
    Two separate mock servers (not one shared one) let both adapters use the identical
    order_id/client_reference, so no field needs to be normalized away before compare.

    The real mock's `unitstypeuom`/`salestaxitem` SuiteQL lookups always return no rows
    ("unseeded by default" — see `scripts/mock_netsuite.py`), so `units`/`taxCode` could
    never appear in either adapter's created body against it. The spy answers just those
    two queries itself (everything else still goes to the real mock), so this proves
    both adapters resolve and send `units`/`taxCode` identically too, not just that they
    query for them."""
    import urllib.request

    old_base_url, _ = mock_netsuite
    new_base_url, _ = second_mock_netsuite
    payload = {
        "order_id": "rich",
        "erp_customer_id": "101",
        "client_reference": "PO-rich",
        "ship_to": "1 Overridden Way, Springfield 62704",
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

    def spy_on(base_url: str, calls: list[tuple[str, str, Any]]) -> object:
        real_urlopen = urllib.request.urlopen
        prefix = len(base_url)

        def wrapper(request: object, *args: object, **kwargs: object) -> object:
            body = json.loads(request.data) if request.data else None
            # The mock's own webhook POST (fired as a side effect of creating the order,
            # not sent by either adapter) carries a timestamp-based event_id — exclude it,
            # not just the adapter calls that matter for this comparison.
            if "/erp/webhook/" not in request.full_url:
                calls.append((request.get_method(), request.full_url[prefix:], body))
            query = (body or {}).get("q", "") if request.full_url.endswith("/suiteql") else ""
            if "FROM unitstypeuom" in query or "FROM salestaxitem" in query:
                return _Resp({"items": [{"id": "77"}], "count": 1, "hasMore": False})
            return real_urlopen(request, *args, **kwargs)

        return wrapper

    old_calls: list[tuple[str, str, Any]] = []
    with patch("urllib.request.urlopen", spy_on(old_base_url, old_calls)):
        old_result = _old().submit(_target(old_base_url), dict(payload))
    new_calls: list[tuple[str, str, Any]] = []
    with patch("urllib.request.urlopen", spy_on(new_base_url, new_calls)):
        new_result = _engine().submit(_target(new_base_url), dict(payload))

    assert old_result.success and new_result.success

    old_create = next(c for c in old_calls if c[1] == "/services/rest/record/v1/salesOrder")
    created_items = old_create[2]["item"]["items"]
    assert created_items[0]["units"]["id"] == "77"
    assert created_items[0]["taxCode"]["id"] == "77"

    assert old_calls == new_calls


def test_cancel_of_an_already_gone_order_succeeds_for_both(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    """A `DELETE` on an id that was never created 404s — both adapters must treat that
    as "already gone", i.e. success, not an error."""
    base_url, _ = mock_netsuite
    target = _target(base_url)
    old_result = _old().cancel(target, "nonexistent-eid")
    new_result = _engine().cancel(target, "nonexistent-eid")
    assert old_result.success is True
    assert new_result.success is True


@pytest.mark.parametrize(("status", "expected_terminal"), [(401, True), (500, False)])
def test_fetch_status_and_cancel_errors_match(status: int, expected_terminal: bool) -> None:
    """Status polling and the reconciliation sweeper call `fetch_status`/`cancel`
    directly, with no idempotency pre-check in front — unlike `submit`'s error paths,
    these were never differentially tested. A failure here must come back the same way
    (swallowed to `None`/`terminal`) for both adapters, not propagate as an exception
    one adapter's caller doesn't know how to catch."""
    import io
    import json as _json
    import urllib.error

    def fake(request: Any, timeout: float | None = None) -> Any:
        raise urllib.error.HTTPError(
            request.full_url, status, "err", {}, io.BytesIO(_json.dumps({"title": "x"}).encode())
        )

    target = ErpTarget(
        erp_type="NETSUITE",
        base_url="http://netsuite.invalid",
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=_json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
    )
    with patch("urllib.request.urlopen", fake):
        assert _old().fetch_status(target, "123") is None
    with patch("urllib.request.urlopen", fake):
        assert _engine().fetch_status(target, "123") is None

    with patch("urllib.request.urlopen", fake):
        old_cancel = _old().cancel(target, "123")
    with patch("urllib.request.urlopen", fake):
        new_cancel = _engine().cancel(target, "123")
    assert old_cancel.success == new_cancel.success is False
    assert old_cancel.terminal == new_cancel.terminal == expected_terminal


def test_unknown_sku_lands_in_same_category(mock_netsuite: tuple[str, MockNetSuiteState]) -> None:
    base_url, _ = mock_netsuite
    target = _target(base_url)
    payload = {
        "order_id": "ghost",
        "erp_customer_id": "101",
        "lines": [{"product_key": "GHOST-SKU", "quantity": 1}],
    }
    old_result = _old().submit(target, dict(payload))
    new_result = _engine().submit(target, dict(payload))
    assert old_result.success == new_result.success is False
    assert old_result.terminal == new_result.terminal is True
    assert old_result.error == new_result.error
    old_category = classify("erp_rejected", old_result.error or "")
    new_category = classify("erp_rejected", new_result.error or "")
    assert old_category == new_category == ConflictCategory.PRODUCT_NOT_FOUND


@pytest.fixture
def black_hole() -> Iterator[str]:
    """A real listener that accepts the TCP connection but never responds — forces a
    genuine socket read timeout, the same failure mode `timeout_seconds` exists for,
    without depending on network routing behavior that can vary across environments."""
    import socket

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()
    stop = threading.Event()

    def accept_and_hang() -> None:
        server.settimeout(1.0)
        while not stop.is_set():
            try:
                conn, _ = server.accept()
            except TimeoutError:
                continue
            stop.wait()
            conn.close()

    thread = threading.Thread(target=accept_and_hang, daemon=True)
    thread.start()
    try:
        yield f"http://{host}:{port}"
    finally:
        stop.set()
        server.close()
        thread.join(timeout=5)


def test_timeout_lands_in_same_category_and_is_not_terminal(black_hole: str) -> None:
    """A connection that hangs forever times out the same way a slow NetSuite would —
    proves the "network failure is always transient" fix lands in `ERP_UNREACHABLE`,
    not `OTHER`."""
    target = ErpTarget(
        erp_type="NETSUITE",
        base_url=black_hole,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=json.dumps({"consumer_secret": _CONSUMER_SECRET, "token_secret": _TOKEN_SECRET}),
    )
    old_result = _old(timeout_seconds=0.3).submit(target, _order_payload("old_timeout"))
    new_result = _engine(timeout_seconds=0.3).submit(target, _order_payload("new_timeout"))
    assert not old_result.success and not new_result.success
    assert old_result.terminal is False and new_result.terminal is False
    old_category = classify("erp_rejected", old_result.error or "")
    new_category = classify("erp_rejected", new_result.error or "")
    assert old_category == new_category == ConflictCategory.ERP_UNREACHABLE


def test_reads_match_after_submit_fulfil_and_invoice(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    """Status polling and the reconciliation sweeper depend on these five read methods —
    submit, fulfil and invoice ONE order (state the two adapters share, same mock), then
    assert old == new on the whole dataclass results for every read."""
    base_url, state = mock_netsuite
    target = _target(base_url)
    result = _old().submit(target, _order_payload("reads_parity", client_reference="PO-reads"))
    assert result.success, result.error
    order_id = result.erp_order_id  # NetSuite's own internal id, not the external order_id
    assert order_id is not None
    state.add_fulfillment(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])
    state.add_invoice(order_id, [{"item_id": "201", "itemid": "ANVIL", "quantity": 2}])

    old, new = _old(), _engine()
    assert old.fetch_status(target, order_id) == new.fetch_status(target, order_id)
    assert old.fetch_order(target, order_id) == new.fetch_order(target, order_id)
    assert old.fetch_order(target, "999999") == new.fetch_order(target, "999999")
    assert old.fetch_shipments(target, order_id) == new.fetch_shipments(target, order_id)
    assert old.fetch_invoices(target, order_id) == new.fetch_invoices(target, order_id)
    old_partner = old.fetch_partner_orders(target, "101")
    new_partner = new.fetch_partner_orders(target, "101")
    assert old_partner == new_partner
    assert any(o.erp_order_id == order_id for o in old_partner)
