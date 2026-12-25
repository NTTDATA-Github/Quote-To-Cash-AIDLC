"""OrderService — the write side (commands) for orders.

Two ways an order enters the system: `observe_erp_order` adopts a sales order that
already exists in the ERP (pull). `submit_order` starts a new one on a reseller's
behalf against an issued quote (push) — it starts the real event-sourced lifecycle
(OrderSubmitted -> ... -> SENT_TO_ERP/REJECTED), picked up by the `order-processing`
and `order-delivery` consumers (see `ordering.application.processing`,
`integration.erp.application.delivery`). This service knows nothing about quotes
itself (ordering doesn't import quoting internals) — the caller resolves the quote
and passes plain lines and routing.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Protocol

from src.shared.eventsourcing import AggregateNotFound
from src.shared.money import Money
from src.shared.types import OrderId, TenantId, generate_id

from ..domain.aggregate import Order
from ..domain.models import OrderLine

if TYPE_CHECKING:
    from src.shared.eventsourcing import EventSourcedRepository


class ObservedLine(Protocol):
    """A product line the ERP adapter already translated. Sales does not import it."""

    product_key: str
    quantity: str
    unit_price: str
    currency: str


class OrderService:
    def __init__(self, repository: EventSourcedRepository[Order]) -> None:
        self._repository = repository

    def observe_erp_order(
        self,
        *,
        tenant_id: TenantId,
        erp_instance_id: str,
        erp_order_id: str,
        client_reference: str,
        lines: list[ObservedLine] | tuple[ObservedLine, ...],
        subsidiary_id: str,
        client_reference_is_erp_native: bool = False,
    ) -> OrderId | None:
        """Adopt `erp_order_id` if we have not already. The id is stable so a second poll
        is a no-op even before the projection has caught up.

        Returns None when the company on the quotation is not a known subsidiary, or when
        the document has no product line we can follow.
        """
        order_id = OrderId(f"ord_{erp_instance_id}_{erp_order_id}")
        try:
            self._repository.get(str(order_id))
        except AggregateNotFound:
            pass
        else:
            return order_id

        if not subsidiary_id:
            return None

        order_lines: list[OrderLine] = []
        for index, line in enumerate(lines, start=1):
            if not line.product_key:
                continue
            quantity = Decimal(str(line.quantity))
            if quantity <= 0:
                continue
            price = None
            if line.unit_price not in ("", None):
                price = Money(Decimal(str(line.unit_price)), line.currency or "USD")
            order_lines.append(
                OrderLine(
                    product_key=line.product_key,
                    quantity=quantity,
                    unit_of_measure="",
                    line_id=f"{order_id}_{index}",
                    unit_price=price,
                )
            )
        if not order_lines:
            return None
        order = Order.observe(
            order_id=order_id,
            tenant_id=tenant_id,
            client_reference=client_reference or erp_order_id,
            lines=order_lines,
            erp_instance_id=erp_instance_id,
            erp_order_id=erp_order_id,
            subsidiary_id=subsidiary_id,
            client_reference_is_erp_native=client_reference_is_erp_native or not client_reference,
        )
        self._repository.save(order)
        return order_id

    def cancel_order(self, order_id: OrderId, reason: str) -> None:
        order = self._repository.get(order_id)
        order.cancel(reason)
        self._repository.save(order)

    def submit_order(
        self,
        *,
        tenant_id: TenantId,
        client_reference: str,
        lines: list[OrderLine],
        quote_id: str,
        subsidiary_id: str,
        end_customer_name: str,
        ship_to: str,
        routed_to_erp_instance_id: str,
    ) -> OrderId:
        """Place a new order on the reseller's behalf, priced by an already-issued quote.
        Emits OrderSubmitted and leaves routing/delivery to the order-processing and
        order-delivery consumers — this call only starts the lifecycle."""
        order_id = OrderId(generate_id("ord"))
        order = Order.submit(
            order_id=order_id,
            tenant_id=tenant_id,
            client_reference=client_reference,
            lines=lines,
            quote_id=quote_id,
            subsidiary_id=subsidiary_id,
            end_customer_name=end_customer_name,
            ship_to=ship_to,
            routed_to_erp_instance_id=routed_to_erp_instance_id,
        )
        self._repository.save(order)
        return order_id
