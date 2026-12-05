"""Over-count detection (taxonomy #11, ADR-0027): a cumulative shipped/invoiced quantity that
exceeds what was ordered is surfaced, not silently accepted. Detected by the aggregate's
derived `over_counted_lines()`; the fulfillment consumer reports it to an anomaly sink.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.modules.sales.ordering.application.fulfillment_consumer import OrderFulfillmentConsumer
from src.modules.sales.ordering.domain.aggregate import Order
from src.modules.sales.ordering.domain.models import OrderLine
from src.shared.eventsourcing import EventSourcedRepository, InMemoryEventStore
from src.shared.types import OrderId, TenantId


def _confirmed_order(repo: EventSourcedRepository[Order]) -> OrderId:
    order = Order.submit(
        order_id=OrderId("ord_1"),
        tenant_id=TenantId("t"),
        client_reference="r",
        lines=[OrderLine(product_key="ANVIL", quantity=1, unit_of_measure="EA", line_id="l_a")],
        routed_to_erp_instance_id="conn_1",
    )
    order.validate()
    order.accept()
    order.send_to_erp("S1")
    order.confirm()
    repo.save(order)
    return OrderId("ord_1")


@dataclass
class _Event:
    event_type: str
    payload: dict[str, Any]


class _Sink:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[tuple[str, str, str, str]]]] = []

    def over_counted(self, order_id: str, lines: list[tuple[str, str, str, str]]) -> None:
        self.calls.append((order_id, lines))


def test_over_counted_lines_flags_shipped_over_ordered() -> None:
    repo: EventSourcedRepository[Order] = EventSourcedRepository(InMemoryEventStore(), Order)
    order = repo.get(_confirmed_order(repo))
    order.record_fulfillment("l_a", Decimal("3"))  # ordered 1, shipped 3
    assert order.over_counted_lines() == [("l_a", "shipped", "1", "3")]


def test_consumer_reports_over_count_to_the_sink() -> None:
    repo: EventSourcedRepository[Order] = EventSourcedRepository(InMemoryEventStore(), Order)
    _confirmed_order(repo)
    sink = _Sink()
    consumer = OrderFulfillmentConsumer(repo, anomalies=sink)
    consumer.handle(
        _Event(
            "ShipmentRecorded",
            {"order_id": "ord_1", "lines": [{"line_id": "l_a", "quantity": "3"}]},
        )
    )
    assert sink.calls == [("ord_1", [("l_a", "shipped", "1", "3")])]


def test_consumer_is_silent_when_within_ordered() -> None:
    repo: EventSourcedRepository[Order] = EventSourcedRepository(InMemoryEventStore(), Order)
    _confirmed_order(repo)
    sink = _Sink()
    consumer = OrderFulfillmentConsumer(repo, anomalies=sink)
    consumer.handle(
        _Event(
            "ShipmentRecorded",
            {"order_id": "ord_1", "lines": [{"line_id": "l_a", "quantity": "1"}]},
        )
    )
    assert sink.calls == []
