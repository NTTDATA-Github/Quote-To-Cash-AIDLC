"""OrderProcessor — consumes OrderSubmitted and validates the tenant's binding to the
erp_instance the order was already routed to (by its quote, at issue time — Increment 7).
This is the `order-processing` consumer's logic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.shared.types import ErpInstanceId, TenantId

if TYPE_CHECKING:
    from src.shared.eventsourcing import EventSourcedRepository, StoredEvent

    from ..domain.aggregate import Order
    from .ports import BindingQuery


class OrderProcessor:
    def __init__(self, repository: EventSourcedRepository[Order], bindings: BindingQuery) -> None:
        self._repository = repository
        self._bindings = bindings

    def handle(self, event: StoredEvent) -> None:
        if event.event_type != "OrderSubmitted":
            return
        payload = event.payload
        tenant_id = TenantId(str(payload["tenant_id"]))
        erp_instance_id = ErpInstanceId(str(payload["routed_to_erp_instance_id"]))

        order = self._repository.get(str(payload["order_id"]))

        if self._bindings.is_bound(tenant_id, erp_instance_id):
            order.validate()
            order.accept()
        else:
            order.reject("no_binding", "no verified binding to the target erp_instance")

        self._repository.save(order)
