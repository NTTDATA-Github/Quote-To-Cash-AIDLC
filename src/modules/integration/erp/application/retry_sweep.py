"""RetrySweeper — BE-28's periodic mechanism for a live `RetryPolicySpec`'s own schedule.

`DeliveryHandler` tracks each order's real attempt count and computed `next_retry_at`
(when a live schedule exists for its erp_type) but never redrives delivery itself — this
is that redrive, on a schedule instead of the queue's own fixed redrive. Same split as
`ReconcileSweeper`/`ReconcileScheduler`: this class is the profile-agnostic application
logic (unit-testable with an in-memory repository), the periodic SQL scan that finds due
order ids lives in `src/worker/retry_scheduler.py` (postgres-only, like reconcile's own
scheduler).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from src.modules.sales.ordering.domain.errors import OrderInvalidTransition
from src.shared.eventsourcing.errors import AggregateNotFound, ConcurrencyError

if TYPE_CHECKING:
    from src.modules.sales.ordering.domain.aggregate import Order
    from src.shared.eventsourcing import EventSourcedRepository

log = logging.getLogger(__name__)


class RetrySweeper:
    def __init__(self, repository: EventSourcedRepository[Order]) -> None:
        self._repository = repository

    def run(self, due_order_ids: list[str]) -> int:
        """Redrives each order id the caller found due. Re-checks state and
        `retry_next_retry_at` on the real aggregate (not the projection the ids came from,
        which can lag) before acting, since an order can stop being due between that scan
        and this call — another redrive already in flight, an operator's own manual retry,
        or a success in between. Returns the count actually redriven."""
        redriven = 0
        for order_id in due_order_ids:
            try:
                order = self._repository.get(order_id)
            except AggregateNotFound:
                continue
            if not order.retry_next_retry_at:
                continue
            try:
                order.retry_delivery()
            except OrderInvalidTransition:
                continue
            try:
                self._repository.save(order)
            except ConcurrencyError:
                log.info("skip order_id=%s — changed since this sweep's scan", order_id)
                continue
            redriven += 1
        return redriven
