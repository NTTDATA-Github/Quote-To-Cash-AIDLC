"""Operator-initiated re-drive of a failed delivery (ADR-0027 step 4): re-queue a rejected or
retrying order so the delivery handler submits again. The lifecycle is otherwise monotonic, so
this is a deliberate operator-only exception from a failed-delivery state.
"""

from __future__ import annotations

import pytest

from src.modules.sales.ordering.domain.aggregate import Order
from src.modules.sales.ordering.domain.errors import OrderInvalidTransition
from src.modules.sales.ordering.domain.models import OrderLine, OrderState
from src.shared.types import OrderId, TenantId


def _order() -> Order:
    return Order.submit(
        order_id=OrderId("ord_1"),
        tenant_id=TenantId("t"),
        client_reference="r",
        lines=[OrderLine(product_key="ANVIL", quantity=1, unit_of_measure="EA", line_id="l_a")],
        routed_to_erp_instance_id="conn_1",
    )


def test_retry_delivery_requeues_a_rejected_order() -> None:
    order = _order()
    order.validate()
    order.accept()
    order.reject("erp_rejected", "customer on hold")
    assert order.state is OrderState.REJECTED

    order.retry_delivery()
    # re-emitting OrderReadyForDelivery puts it back to ACCEPTED, so delivery runs again
    assert order.state is OrderState.ACCEPTED


def test_retry_delivery_requeues_a_retrying_order() -> None:
    order = _order()
    order.validate()
    order.accept()
    order.mark_retrying(1, "")
    assert order.state is OrderState.RETRYING

    order.retry_delivery()
    assert order.state is OrderState.ACCEPTED


def test_retry_delivery_is_rejected_from_a_non_failed_state() -> None:
    order = _order()
    order.validate()  # VALIDATED — never attempted delivery
    with pytest.raises(OrderInvalidTransition):
        order.retry_delivery()
