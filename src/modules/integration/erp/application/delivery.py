"""DeliveryHandler — the `order-delivery` consumer.

Consumes `OrderReadyForDelivery`, resolves the target erp_instance, reads the order
payload, submits via the ERP adapter, and drives the order aggregate:
- success  -> send_to_erp(erp_order_id)
- terminal -> reject
- transient-> mark_retrying + raise (so the queue redrives the message)
"""

from __future__ import annotations

import logging
from contextlib import AbstractContextManager, nullcontext
from typing import TYPE_CHECKING, Protocol

from src.shared.types import ErpInstanceId, OrderId

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.shared.eventsourcing import StoredEvent

    from .ports import ErpAdapter, ErpInstanceResolver, OrderCommandPort, OrderReader

log = logging.getLogger(__name__)


class DeliveryRetry(Exception):
    """Raised to signal the queue to redrive the message (transient ERP failure)."""


class DeliveryFailureSink(Protocol):
    """Told about every failed delivery so an operator can see it, and told when a later
    delivery succeeds so the conflict closes. Optional: without one, failures are only recorded
    on the order itself."""

    def record(
        self, order_id: OrderId, *, reason_code: str, reason: str, terminal: bool
    ) -> None: ...

    def cleared(self, order_id: OrderId) -> None: ...


class DeliveryHandler:
    def __init__(
        self,
        *,
        erp_instances: ErpInstanceResolver,
        orders_read: OrderReader,
        orders_cmd: OrderCommandPort,
        adapter_for: Callable[[str], ErpAdapter],
        failures: DeliveryFailureSink | None = None,
        check_recorder: Callable[[str, bool, str | None], None] | None = None,
        request_tracker: Callable[[str], AbstractContextManager[None]] | None = None,
    ) -> None:
        self._erp_instances = erp_instances
        self._orders_read = orders_read
        self._orders_cmd = orders_cmd
        self._adapter_for = adapter_for
        self._failures = failures
        # BE-12: told whether a real `submit` just succeeded or failed — (erp_instance_id,
        # succeeded, note) — so the `sending` connection check reflects a real outcome
        # without this handler ever firing one itself. Optional: without one, `sending`
        # just stays `not_run` forever, same as today.
        self._check_recorder = check_recorder
        # BE-20: held for exactly the duration of the real `submit` call below, so
        # `ErpInstance.in_use_requests` (the connection's real-time "requests in use")
        # reflects an actual in-flight request, never a value derived any other way.
        # Optional: without one, `in_use_requests` just stays 0.
        self._request_tracker = request_tracker

    def _reject(self, order_id: OrderId, reason_code: str, message: str) -> None:
        self._orders_cmd.reject(order_id, reason_code, message)
        if self._failures is not None:
            self._failures.record(order_id, reason_code=reason_code, reason=message, terminal=True)

    def handle(self, event: StoredEvent) -> None:
        if event.event_type != "OrderReadyForDelivery":
            return
        order_id = OrderId(str(event.payload["order_id"]))
        erp_instance_id = ErpInstanceId(str(event.payload["owning_erp_instance_id"]))

        target = self._erp_instances.resolve(erp_instance_id)
        if target is None:
            self._reject(order_id, "erp_instance_unavailable", "target ERP instance unavailable")
            return

        payload = self._orders_read.read_payload(order_id)
        if payload is None:
            # Not "doesn't exist" - the projection this reads from is written by a
            # separate consumer of the same event stream, with no ordering guarantee
            # relative to this handler. A fresh order can reach here before that
            # consumer has caught up; redrive instead of rejecting a real order.
            raise DeliveryRetry("order payload not yet visible")

        adapter = self._adapter_for(target.erp_type)
        # Declared, not gated on yet (ADR-0015) — logged so a capability gap (e.g. this
        # ERP doesn't support tax) is visible in context, rather than only inferable
        # from reading the adapter's own source.
        log.debug(
            "submitting via %s, capabilities=%s",
            target.erp_type,
            sorted(getattr(adapter, "capabilities", frozenset())),
        )
        tracker = (
            self._request_tracker(str(erp_instance_id)) if self._request_tracker else nullcontext()
        )
        with tracker:
            result = adapter.submit(target, payload)
        # Only a connection-level problem (unreachable, rejected auth, a classified HTTP
        # error) counts against the connection's health — a rejected order (bad SKU,
        # missing field) is a problem with that order, not with reaching the ERP, and
        # recording it as `sending: failed` would mislead an operator into investigating
        # the wrong thing. Never let a recorder error abort an otherwise-successful or
        # otherwise-handled delivery (BE-12 advisor review).
        if self._check_recorder is not None and (result.success or result.connection_problem):
            try:
                self._check_recorder(str(erp_instance_id), result.success, result.error)
            except Exception:
                log.exception("check_recorder failed for erp_instance %s", erp_instance_id)
        if result.success:
            assert result.erp_order_id is not None
            self._orders_cmd.send_to_erp(
                order_id,
                result.erp_order_id,
                request_body=result.request_body or "",
                line_item_codes=result.line_item_codes or {},
            )
            if self._failures is not None:
                self._failures.cleared(order_id)
        elif result.terminal:
            self._reject(order_id, "erp_rejected", result.error or "ERP rejected the order")
        else:
            message = result.error or "transient ERP failure"
            self._orders_cmd.mark_retrying(order_id, attempt=1, next_retry_at="")
            if self._failures is not None:
                self._failures.record(
                    order_id, reason_code="erp_unavailable", reason=message, terminal=False
                )
            raise DeliveryRetry(message)
