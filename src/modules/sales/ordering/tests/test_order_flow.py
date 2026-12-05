"""Adopting a sales order that already exists in the ERP, and submitting a new one."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from src.modules.sales.ordering.application.order_service import OrderService
from src.modules.sales.ordering.domain.aggregate import Order
from src.modules.sales.ordering.domain.models import OrderLine, OrderState
from src.shared.eventsourcing import EventSourcedRepository, InMemoryEventStore
from src.shared.types import ErpInstanceId, TenantId


def test_observe_erp_order_links_it_without_creating_one() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    service = OrderService(repo)
    line = SimpleNamespace(product_key="DEMO-BOX", quantity="2", unit_price="100", currency="USD")

    order_id = service.observe_erp_order(
        tenant_id=TenantId("tnt_a"),
        erp_instance_id="conn_1",
        erp_order_id="S00042",
        client_reference="PO-9",
        lines=[line],
        subsidiary_id="sub_demo",
    )
    again = service.observe_erp_order(
        tenant_id=TenantId("tnt_a"),
        erp_instance_id="conn_1",
        erp_order_id="S00042",
        client_reference="PO-9",
        lines=[line],
        subsidiary_id="sub_demo",
    )

    assert order_id == again
    order = repo.get(order_id)
    assert order.state is OrderState.SENT_TO_ERP
    assert order.erp_order_id == "S00042"
    assert order.owning_erp_instance_id == ErpInstanceId("conn_1")
    assert order.subsidiary_id == "sub_demo"
    assert order.lines[0].product_key == "DEMO-BOX"
    assert order.lines[0].quantity == Decimal("2")
    assert [record.event_type for record in store.load(str(order_id))] == ["OrderObserved"]


def test_observe_erp_order_refuses_without_a_subsidiary() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    service = OrderService(repo)
    line = SimpleNamespace(product_key="DEMO-BOX", quantity="2", unit_price="100", currency="USD")

    adopted = service.observe_erp_order(
        tenant_id=TenantId("tnt_a"),
        erp_instance_id="conn_1",
        erp_order_id="S00042",
        client_reference="PO-9",
        lines=[line],
        subsidiary_id="",
    )

    assert adopted is None
    assert store.load("ord_conn_1_S00042") == []


def test_submit_order_starts_a_new_lifecycle_distinct_from_observe() -> None:
    store = InMemoryEventStore()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(store, Order)
    service = OrderService(repo)

    order_id = service.submit_order(
        tenant_id=TenantId("tnt_a"),
        client_reference="PO-9",
        lines=[
            OrderLine(product_key="ANVIL", quantity=Decimal(2), unit_of_measure="EA", line_id="l1")
        ],
        quote_id="qot_1",
        subsidiary_id="sub_demo",
        end_customer_name="Downstream Co",
        ship_to="1 Main St",
        routed_to_erp_instance_id="conn_1",
    )

    order = repo.get(order_id)
    assert order.state is OrderState.SUBMITTED
    assert order.lines[0].product_key == "ANVIL"
    assert [record.event_type for record in store.load(str(order_id))] == ["OrderSubmitted"]
