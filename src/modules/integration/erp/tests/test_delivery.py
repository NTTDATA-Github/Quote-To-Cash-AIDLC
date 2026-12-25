from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest

from src.modules.integration.erp.application.delivery import DeliveryHandler, DeliveryRetry
from src.modules.integration.erp.application.ports import ErpTarget, SubmissionResult
from src.modules.integration.erp.infrastructure.stub_adapter import StubErpAdapter
from src.shared.eventsourcing import StoredEvent

if TYPE_CHECKING:
    from collections.abc import Iterator

    from src.shared.types import ErpInstanceId, OrderId


def _ready_event(order_id: str = "ord_1", erp_instance_id: str = "conn_1") -> StoredEvent:
    return StoredEvent(
        stream_id=order_id,
        aggregate_type="Order",
        version=3,
        event_type="OrderReadyForDelivery",
        event_id="e1",
        occurred_at=datetime.now(UTC),
        payload={"order_id": order_id, "owning_erp_instance_id": erp_instance_id},
    )


class FakeErpInstances:
    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None:
        return ErpTarget(
            erp_type="ODOO",
            base_url="http://odoo",
            credentials={"database": "odoo", "username": "admin"},
            secret="x",
        )


class FakeOrders:
    def read_payload(self, order_id: OrderId) -> dict[str, Any] | None:
        return {"client_reference": "PO-1", "lines": [{"product_key": "ANVIL", "quantity": 1}]}


class RecordingCommands:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def send_to_erp(
        self,
        order_id: OrderId,
        erp_order_id: str,
        request_body: str = "",
        line_item_codes: dict[str, str] | None = None,
    ) -> None:
        self.calls.append(("send_to_erp", (order_id, erp_order_id)))

    def reject(self, order_id: OrderId, reason_code: str, message: str) -> None:
        self.calls.append(("reject", (order_id, reason_code)))

    def mark_retrying(self, order_id: OrderId, attempt: int, next_retry_at: str) -> None:
        self.calls.append(("mark_retrying", (order_id, attempt)))


def _handler(adapter: Any, cmds: RecordingCommands) -> DeliveryHandler:
    return DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=FakeOrders(),
        orders_cmd=cmds,
        adapter_for=lambda _erp_type: adapter,
    )


def test_successful_delivery_sends_to_erp() -> None:
    cmds = RecordingCommands()
    _handler(StubErpAdapter(), cmds).handle(_ready_event())
    assert cmds.calls[0][0] == "send_to_erp"


def test_terminal_failure_rejects() -> None:
    class TerminalAdapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            return SubmissionResult(success=False, error="bad product", terminal=True)

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False, terminal=True)

    cmds = RecordingCommands()
    _handler(TerminalAdapter(), cmds).handle(_ready_event())
    assert cmds.calls == [("reject", ("ord_1", "erp_rejected"))]


def test_transient_failure_marks_retrying_and_raises() -> None:
    class TransientAdapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            return SubmissionResult(success=False, error="timeout", terminal=False)

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False)

    cmds = RecordingCommands()
    with pytest.raises(DeliveryRetry):
        _handler(TransientAdapter(), cmds).handle(_ready_event())
    assert cmds.calls[0][0] == "mark_retrying"


def test_missing_payload_retries_without_rejecting() -> None:
    """Projection lag (postgres profile: a separate consumer writes it, no ordering
    guarantee vs. this handler), not a missing order - must redrive, not reject."""

    class NotYetProjected:
        def read_payload(self, order_id: OrderId) -> dict[str, Any] | None:
            return None

    cmds = RecordingCommands()
    handler = DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=NotYetProjected(),
        orders_cmd=cmds,
        adapter_for=lambda _erp_type: StubErpAdapter(),
    )
    with pytest.raises(DeliveryRetry):
        handler.handle(_ready_event())
    assert cmds.calls == []


def test_request_tracker_wraps_exactly_the_real_submit_call() -> None:
    """BE-20: held for exactly the duration of the real `submit` call — in use while it
    runs, released once it returns, even on a terminal failure."""
    in_use: list[int] = []

    class _RecordingAdapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            in_use.append(1)  # the tracker was held while this ran
            return SubmissionResult(success=True, erp_order_id="erp_1")

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False)

    from contextlib import contextmanager

    tracked: list[str] = []

    @contextmanager
    def tracker(erp_instance_id: str) -> Iterator[None]:
        tracked.append(f"enter:{erp_instance_id}")
        yield
        tracked.append(f"exit:{erp_instance_id}")

    adapter: Any = _RecordingAdapter()
    cmds = RecordingCommands()
    handler = DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=FakeOrders(),
        orders_cmd=cmds,
        adapter_for=lambda _erp_type: adapter,
        request_tracker=tracker,
    )
    handler.handle(_ready_event(erp_instance_id="conn_1"))
    assert tracked == ["enter:conn_1", "exit:conn_1"]
    assert in_use == [1]


class RecordingSink:
    def __init__(self) -> None:
        self.events: list[tuple[str, Any]] = []

    def record(self, order_id: OrderId, *, reason_code: str, reason: str, terminal: bool) -> None:
        self.events.append(("record", (str(order_id), reason_code, terminal)))

    def cleared(self, order_id: OrderId) -> None:
        self.events.append(("cleared", str(order_id)))


def _handler_with_sink(
    adapter: Any, cmds: RecordingCommands, sink: RecordingSink
) -> DeliveryHandler:
    return DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=FakeOrders(),
        orders_cmd=cmds,
        adapter_for=lambda _erp_type: adapter,
        failures=sink,
    )


def test_rejection_is_reported_to_the_failure_sink_as_terminal() -> None:
    class TerminalAdapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            return SubmissionResult(success=False, error="customer on hold", terminal=True)

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False, terminal=True)

    sink = RecordingSink()
    _handler_with_sink(TerminalAdapter(), RecordingCommands(), sink).handle(_ready_event())
    assert sink.events == [("record", ("ord_1", "erp_rejected", True))]


def test_transient_failure_is_reported_as_retryable_before_the_retry() -> None:
    class TransientAdapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            return SubmissionResult(success=False, error="timeout", terminal=False)

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False)

    sink = RecordingSink()
    with pytest.raises(DeliveryRetry):
        _handler_with_sink(TransientAdapter(), RecordingCommands(), sink).handle(_ready_event())
    assert sink.events == [("record", ("ord_1", "erp_unavailable", False))]


def _adapter_returning(result: SubmissionResult) -> Any:
    class _Adapter:
        def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
            return result

        def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
            return None

        def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
            return SubmissionResult(success=False, terminal=True)

    return _Adapter()


def _handler_with_recorder(adapter: Any, recorder: Any) -> DeliveryHandler:
    return DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=FakeOrders(),
        orders_cmd=RecordingCommands(),
        adapter_for=lambda _erp_type: adapter,
        check_recorder=recorder,
    )


def test_a_rejected_order_is_not_recorded_as_a_connection_problem() -> None:
    """BE-12: a bad SKU/business rejection (`connection_problem=False`, the default) must
    not flip the connection's health to unreachable."""
    calls: list[tuple[str, bool, str | None]] = []
    result = SubmissionResult(success=False, error="unknown SKU", terminal=True)
    recorder = lambda eid, ok, note: calls.append((eid, ok, note))  # noqa: E731
    _handler_with_recorder(_adapter_returning(result), recorder).handle(_ready_event())
    assert calls == []


def test_a_connection_level_rejection_is_recorded_as_sending_failed() -> None:
    calls: list[tuple[str, bool, str | None]] = []
    result = SubmissionResult(
        success=False, error="HTTP 401", terminal=True, connection_problem=True
    )
    recorder = lambda eid, ok, note: calls.append((eid, ok, note))  # noqa: E731
    _handler_with_recorder(_adapter_returning(result), recorder).handle(_ready_event())
    assert calls == [("conn_1", False, "HTTP 401")]


def test_a_transient_failure_is_recorded_too() -> None:
    calls: list[tuple[str, bool, str | None]] = []
    result = SubmissionResult(
        success=False, error="cannot reach ERP", terminal=False, connection_problem=True
    )
    recorder = lambda eid, ok, note: calls.append((eid, ok, note))  # noqa: E731
    with pytest.raises(DeliveryRetry):
        _handler_with_recorder(_adapter_returning(result), recorder).handle(_ready_event())
    assert calls == [("conn_1", False, "cannot reach ERP")]


def test_a_success_is_recorded_as_sending_passed() -> None:
    calls: list[tuple[str, bool, str | None]] = []
    result = SubmissionResult(success=True, erp_order_id="SO-1")
    recorder = lambda eid, ok, note: calls.append((eid, ok, note))  # noqa: E731
    _handler_with_recorder(_adapter_returning(result), recorder).handle(_ready_event())
    assert calls == [("conn_1", True, None)]


def test_a_raising_recorder_does_not_break_an_otherwise_successful_delivery() -> None:
    def _boom(*_args: Any) -> None:
        raise RuntimeError("health store is down")

    result = SubmissionResult(success=True, erp_order_id="SO-1")
    cmds = RecordingCommands()
    handler = DeliveryHandler(
        erp_instances=FakeErpInstances(),
        orders_read=FakeOrders(),
        orders_cmd=cmds,
        adapter_for=lambda _erp_type: _adapter_returning(result),
        check_recorder=_boom,
    )
    handler.handle(_ready_event())  # must not raise
    assert cmds.calls[0][0] == "send_to_erp"


def test_successful_delivery_clears_the_order_in_the_failure_sink() -> None:
    sink = RecordingSink()
    _handler_with_sink(StubErpAdapter(), RecordingCommands(), sink).handle(_ready_event())
    assert sink.events == [("cleared", "ord_1")]
