"""BE-28: a live `RetryPolicySpec` schedule actually governing real delivery's retry
timing (attempt count + delay) — `DeliveryHandler`'s transient branch, the real `Order`
aggregate, and `RetrySweeper` wired together exactly as `composition.py` wires them,
against a real (in-memory) event-sourced repository, not fakes standing in for the
aggregate. `test_delivery.py` covers `DeliveryHandler` in isolation with fakes; this file
is the integration proof the ticket's acceptance criteria ask for."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from src.modules.integration.erp.application.delivery import DeliveryHandler, DeliveryRetry
from src.modules.integration.erp.application.ports import ErpTarget, SubmissionResult
from src.modules.integration.erp.application.retry_sweep import RetrySweeper
from src.modules.integration.erp.type_document.domain.models import RetryPolicySpec
from src.modules.sales.ordering.application.adapters import OrderCommandAdapter
from src.modules.sales.ordering.domain.aggregate import Order
from src.modules.sales.ordering.domain.models import OrderLine, OrderState
from src.shared.eventsourcing import EventSourcedRepository, InMemoryEventStore, StoredEvent
from src.shared.types import ErpInstanceId, OrderId, TenantId


def _accepted_order(repo: EventSourcedRepository[Order], order_id: str = "ord_1") -> None:
    order = Order.submit(
        order_id=OrderId(order_id),
        tenant_id=TenantId("t"),
        client_reference="r",
        lines=[OrderLine(product_key="ANVIL", quantity=1, unit_of_measure="EA", line_id="l_a")],
        routed_to_erp_instance_id="conn_1",
    )
    order.validate()
    order.accept()
    repo.save(order)


def _ready_event(order_id: str = "ord_1") -> StoredEvent:
    return StoredEvent(
        stream_id=order_id,
        aggregate_type="Order",
        version=3,
        event_type="OrderReadyForDelivery",
        event_id="e1",
        occurred_at=datetime.now(UTC),
        payload={"order_id": order_id, "owning_erp_instance_id": "conn_1"},
    )


class _FakeErpInstances:
    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None:
        return ErpTarget(erp_type="ODOO", base_url="http://odoo", credentials={}, secret="x")


class _RepoBackedOrders:
    """`read_payload` is a fixed stand-in (irrelevant to this ticket, same shape
    `test_delivery.py`'s own `FakeOrders` uses); `read_retry_attempt` reads the real
    aggregate off `repo`, same as `OrderReaderAdapter` does in production."""

    def __init__(self, repo: EventSourcedRepository[Order]) -> None:
        self._repo = repo

    def read_payload(self, order_id: OrderId) -> dict[str, Any] | None:
        return {"client_reference": "PO-1", "lines": [{"product_key": "ANVIL", "quantity": 1}]}

    def read_retry_attempt(self, order_id: OrderId) -> int:
        return self._repo.get(order_id).retry_attempt


class _FlakyAdapter:
    """Fails transiently on its first `fail_times` calls, succeeds after."""

    def __init__(self, fail_times: int = 1) -> None:
        self.calls = 0
        self._fail_times = fail_times

    def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
        self.calls += 1
        if self.calls <= self._fail_times:
            return SubmissionResult(success=False, error="timeout", terminal=False)
        return SubmissionResult(success=True, erp_order_id="SO-1")

    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
        return None

    def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
        return SubmissionResult(success=False)


class _AlwaysFailAdapter:
    def submit(self, target: ErpTarget, payload: dict[str, Any]) -> SubmissionResult:
        return SubmissionResult(success=False, error="timeout", terminal=False)

    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None:
        return None

    def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult:
        return SubmissionResult(success=False)


def _handler(repo, adapter, policy, now) -> DeliveryHandler:
    return DeliveryHandler(
        erp_instances=_FakeErpInstances(),
        orders_read=_RepoBackedOrders(repo),
        orders_cmd=OrderCommandAdapter(repo),
        adapter_for=lambda _erp_type: adapter,
        retry_policy_for=lambda _erp_type: policy,
        clock=lambda: now,
    )


def test_first_transient_failure_schedules_the_first_interval() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    policy = RetryPolicySpec(
        schedule_minutes=[10, 30], then_every_minutes=60, give_up_after_hours=2
    )
    adapter = _FlakyAdapter(fail_times=1)
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    _handler(repo, adapter, policy, now).handle(_ready_event())

    assert adapter.calls == 1
    order = repo.get(OrderId("ord_1"))
    assert order.state is OrderState.RETRYING
    assert order.retry_attempt == 1
    assert order.retry_next_retry_at == (now + timedelta(minutes=10)).isoformat()


def test_no_live_policy_leaves_todays_fixed_queue_redrive_unchanged() -> None:
    """Acceptance criterion: with no approved schedule, behavior is exactly what it was
    before this ticket — `mark_retrying(1, "")` and raise, so the queue's own redrive
    still does the work."""
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    adapter = _FlakyAdapter(fail_times=1)
    handler = DeliveryHandler(
        erp_instances=_FakeErpInstances(),
        orders_read=_RepoBackedOrders(repo),
        orders_cmd=OrderCommandAdapter(repo),
        adapter_for=lambda _erp_type: adapter,
        # no retry_policy_for at all, same as every DeliveryHandler built before BE-28
    )

    try:
        handler.handle(_ready_event())
        raised = False
    except DeliveryRetry:
        raised = True

    assert raised, "no live policy must still raise DeliveryRetry for the queue to redrive"
    order = repo.get(OrderId("ord_1"))
    assert order.state is OrderState.RETRYING
    assert order.retry_attempt == 1
    assert order.retry_next_retry_at == ""


def test_sweep_redrives_a_due_order_and_a_second_success_sends_to_erp() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    policy = RetryPolicySpec(schedule_minutes=[10], then_every_minutes=60, give_up_after_hours=2)
    adapter = _FlakyAdapter(fail_times=1)
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    _handler(repo, adapter, policy, now).handle(_ready_event())
    assert repo.get(OrderId("ord_1")).state is OrderState.RETRYING

    # The scheduler's own SQL scan found this due (its own cadence/time check — not
    # RetrySweeper's job, see its own docstring); RetrySweeper just redrives what it's told.
    redriven = RetrySweeper(repo).run(["ord_1"])

    assert redriven == 1
    assert repo.get(OrderId("ord_1")).state is OrderState.ACCEPTED

    # The redrive re-emitted OrderReadyForDelivery; DeliveryHandler processes it again,
    # same as the queue would for an old-style redrive — this time the adapter succeeds.
    _handler(repo, adapter, policy, now + timedelta(minutes=10)).handle(_ready_event())

    assert adapter.calls == 2
    order = repo.get(OrderId("ord_1"))
    assert order.state is OrderState.SENT_TO_ERP


def test_a_second_failure_uses_the_next_schedule_interval() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    policy = RetryPolicySpec(
        schedule_minutes=[10, 30], then_every_minutes=60, give_up_after_hours=24
    )
    adapter = _AlwaysFailAdapter()
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    _handler(repo, adapter, policy, now).handle(_ready_event())
    assert repo.get(OrderId("ord_1")).retry_attempt == 1

    RetrySweeper(repo).run(["ord_1"])  # back to ACCEPTED, attempt count preserved
    now2 = now + timedelta(minutes=10)
    _handler(repo, adapter, policy, now2).handle(_ready_event())

    order = repo.get(OrderId("ord_1"))
    assert order.retry_attempt == 2
    assert order.retry_next_retry_at == (now2 + timedelta(minutes=30)).isoformat()


def test_give_up_after_the_configured_hours_rejects_instead_of_retrying_forever() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    # Schedule exhausts after 1 attempt; `give_up_after_hours=0` means give up on the very
    # next attempt past the schedule (attempt 2: 1 extra attempt * 60min already exceeds 0).
    policy = RetryPolicySpec(schedule_minutes=[10], then_every_minutes=60, give_up_after_hours=0)
    adapter = _AlwaysFailAdapter()
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    _handler(repo, adapter, policy, now).handle(_ready_event())  # attempt 1, within schedule
    assert repo.get(OrderId("ord_1")).state is OrderState.RETRYING

    RetrySweeper(repo).run(["ord_1"])
    _handler(repo, adapter, policy, now + timedelta(minutes=10)).handle(_ready_event())  # attempt 2

    order = repo.get(OrderId("ord_1"))
    assert order.state is OrderState.REJECTED


def test_sweep_skips_an_order_with_no_scheduled_next_retry() -> None:
    """An order whose transient failure had no live policy (`next_retry_at` stays "") must
    never be picked up by the sweep — it's the queue's own redrive to handle, unchanged."""
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    _accepted_order(repo)
    order = repo.get(OrderId("ord_1"))
    order.mark_retrying(1, "")
    repo.save(order)

    redriven = RetrySweeper(repo).run(["ord_1"])

    assert redriven == 0
    assert repo.get(OrderId("ord_1")).state is OrderState.RETRYING
