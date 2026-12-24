"""Proves the PRODUCTION wiring, not just the adapter in isolation: a real
`OrderReadyForDelivery` event, handled by the real `DeliveryHandler`, resolving its
adapter through the real `build_adapter_registry` (erp_adapter_mode="real", the
default), submitting to a real mock NetSuite server over the wire. Every other test
constructs `ConfigEngineAdapter`/`NetSuiteAdapter` directly — this is the first one that
goes through `composition.py`'s own `_resolve_adapter_for`, so a wiring mistake there
(e.g. the registry swap pointing `adapter_for` at the wrong object) would show up here
and nowhere else."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

import pytest
from scripts.mock_netsuite import MockNetSuiteState, make_handler, seed_default
from src.composition import _resolve_adapter_for
from src.modules.integration.erp.application.delivery import DeliveryHandler
from src.modules.integration.erp.application.ports import ErpTarget
from src.modules.integration.erp.infrastructure.netsuite_adapter import NetSuiteAdapter
from src.shared.config import get_settings
from src.shared.eventsourcing import StoredEvent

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


class _FakeErpInstances:
    def __init__(self, target: ErpTarget) -> None:
        self._target = target

    def resolve(self, erp_instance_id: object) -> ErpTarget:
        return self._target


class _FakeOrders:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def read_payload(self, order_id: object) -> dict[str, Any]:
        return self._payload


class _RecordingCommands:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def send_to_erp(
        self,
        order_id: object,
        erp_order_id: str,
        request_body: str = "",
        line_item_codes: dict[str, str] | None = None,
    ) -> None:
        self.calls.append(("send_to_erp", erp_order_id))

    def reject(self, order_id: object, reason_code: str, message: str) -> None:
        self.calls.append(("reject", (reason_code, message)))

    def mark_retrying(self, order_id: object, attempt: int, next_retry_at: str) -> None:
        self.calls.append(("mark_retrying", attempt))


def _ready_event() -> StoredEvent:
    return StoredEvent(
        stream_id="ord_real_wiring",
        aggregate_type="Order",
        version=1,
        event_type="OrderReadyForDelivery",
        event_id="e1",
        occurred_at=datetime.now(UTC),
        payload={"order_id": "ord_real_wiring", "owning_erp_instance_id": "conn_1"},
    )


def test_order_ready_for_delivery_reaches_the_mock_through_the_real_registry(
    mock_netsuite: tuple[str, MockNetSuiteState],
) -> None:
    base_url, state = mock_netsuite
    target = ErpTarget(
        erp_type="NETSUITE",
        base_url=base_url,
        credentials={"account_id": "TSTDRV", "consumer_key": "ck", "token_id": "ti"},
        secret=f'{{"consumer_secret": "{_CONSUMER_SECRET}", "token_secret": "{_TOKEN_SECRET}"}}',
    )
    payload = {
        "order_id": "ord_real_wiring",
        "erp_customer_id": "101",
        "client_reference": "PO-real-wiring",
        "lines": [{"product_key": "ANVIL", "quantity": 2}],
    }

    # The adapter_for closure composition.py actually builds — same settings, same
    # registry, same code path a running worker uses (erp_adapter_mode="real", the
    # settings default; see `_resolve_adapter_for`'s "stub" branch for the only override).
    adapter_for = _resolve_adapter_for(get_settings())
    cmds = _RecordingCommands()
    handler = DeliveryHandler(
        erp_instances=_FakeErpInstances(target),
        orders_read=_FakeOrders(payload),
        orders_cmd=cmds,
        adapter_for=adapter_for,
    )
    handler.handle(_ready_event())

    assert cmds.calls[0][0] == "send_to_erp"
    erp_order_id = cmds.calls[0][1]
    assert erp_order_id in state.transactions

    # Compare the exact payload with what the OLD adapter would have sent for the
    # identical order, proving the registry swap didn't silently change what reaches
    # the wire for a real delivery, not just for a directly-constructed adapter.
    old_result = NetSuiteAdapter().submit(
        target,
        dict(payload, order_id="ord_real_wiring_old", client_reference="PO-real-wiring-old"),
    )
    assert old_result.success
    old_txn = state.transactions[old_result.erp_order_id]
    new_txn = state.transactions[erp_order_id]
    assert old_txn.entity == new_txn.entity
    assert [line["itemid"] for line in old_txn.lines] == [line["itemid"] for line in new_txn.lines]
    assert [line["quantity"] for line in old_txn.lines] == [
        line["quantity"] for line in new_txn.lines
    ]
