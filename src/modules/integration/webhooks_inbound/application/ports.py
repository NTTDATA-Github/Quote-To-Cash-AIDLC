"""Ports for inbound webhook processing."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from src.modules.integration.erp.domain.status_mapping import CanonicalStatus
    from src.modules.sales.ordering.application.adapters import StatusApplyResult
    from src.shared.types import ErpInstanceId, OrderId


class SecretResolver(Protocol):
    def secret_for(self, erp_instance_id: ErpInstanceId) -> str | None: ...


class DedupStore(Protocol):
    def seen(self, key: str) -> bool: ...
    def mark(self, key: str) -> None: ...


class EventInbox(Protocol):
    """Append-only raw body. Callers do not parse it."""

    def append(self, erp_instance_id: ErpInstanceId, body: bytes) -> None: ...


class OrderLocator(Protocol):
    """Reverse routing: (erp_instance, erp_order_id) -> our order id, or None."""

    def find_order(self, erp_instance_id: ErpInstanceId, erp_order_id: str) -> OrderId | None: ...


class OrderStatusPort(Protocol):
    def apply_status(
        self, order_id: OrderId, status: CanonicalStatus, native_value: str = ""
    ) -> StatusApplyResult: ...


class DivergenceSink(Protocol):
    """Told when an inbound ERP update contradicts the order's state (e.g. a status a
    terminal order forbids), so an operator conflict can be opened. Optional — without one,
    the contradiction is ignored, as it was before (ADR-0026)."""

    def status_rejected(self, order_id: OrderId, attempted_status: str) -> None: ...
