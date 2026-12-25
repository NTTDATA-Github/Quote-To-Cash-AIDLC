"""Reconcile scheduler — periodically sweeps each erp_instance for missed webhook updates.

BE-20: each erp_instance's own `polling` config (`ReconcileSweeper`'s existing loop's
batch size/interval/backoff) drives when and how much of it this scheduler actually
sweeps — no longer a single global cadence sweeping every open order on every tick.
`run_once`'s own call frequency (`interval_seconds`, via `run_forever`) is still the
scheduler's tick resolution: a connection's own interval can make it sweep less often
than that tick, never more often.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.integration.erp.application.reconcile import ReconcileSweeper
    from src.modules.reference.erp_instances.domain.models import ErpInstance
    from src.shared.types import ErpInstanceId

    from .instance_lock import ErpInstanceLock

log = logging.getLogger(__name__)

# Fresh open orders are swept on `polling.every_minutes`; one still open past
# `polling.older_than_days` moves to the slower `polling.older_every_hours` tier instead
# (same two-tier cadence `connections/fixtures.ts.standardPolling` already describes to
# the operator) — tracked separately per erp_instance so a connection buried in old,
# lingering orders doesn't starve its own fresh ones of a normal-cadence sweep.
_Tier = str  # "fresh" | "stale"


class ReconcileScheduler:
    def __init__(
        self,
        sweeper: ReconcileSweeper,
        erp_instances_provider: Callable[[], list[ErpInstance]],
        open_orders_provider: Callable[[ErpInstanceId], list[tuple[str, datetime]]],
        interval_seconds: int,
        lock: ErpInstanceLock | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sweeper = sweeper
        self._erp_instances_provider = erp_instances_provider
        # (erp_order_id, created_at) per open order — `created_at` is what splits an
        # erp_instance's own orders into the fresh/stale tiers below.
        self._open_orders_provider = open_orders_provider
        self._interval = interval_seconds
        # None (default) = no locking — fine for a single replica (tests, local dev).
        # A real `PostgresErpInstanceLock` is what makes running >1 `worker` replica safe.
        self._lock = lock
        self._clock = clock
        self._next_due: dict[tuple[str, _Tier], float] = {}

    def run_forever(self) -> None:  # pragma: no cover - long-running loop
        while True:
            self.run_once()
            time.sleep(self._interval)

    def run_once(self) -> None:
        now = self._clock()
        for erp_instance in self._erp_instances_provider():
            try:
                self._sweep_one(erp_instance, now)
            except Exception:
                # unreachable ERP) must not stop the sweep for every other erp_instance,
                # or kill this loop until the next scheduler restart.
                log.exception(
                    "reconcile sweep failed for erp_instance_id=%s", erp_instance.erp_instance_id
                )

    def _due(self, erp_instance_id: str, tier: _Tier, now: float) -> bool:
        return now >= self._next_due.get((erp_instance_id, tier), 0.0)

    def _sweep_one(self, erp_instance: ErpInstance, now: float) -> None:
        erp_instance_id = erp_instance.erp_instance_id
        key = str(erp_instance_id)
        polling = erp_instance.polling
        due_fresh = self._due(key, "fresh", now)
        due_stale = self._due(key, "stale", now)
        if not due_fresh and not due_stale:
            return

        cutoff = datetime.now(UTC) - timedelta(days=polling.older_than_days)
        rows = self._open_orders_provider(erp_instance_id)
        order_ids: list[str] = []
        if due_fresh:
            fresh = [erp_order_id for erp_order_id, created_at in rows if created_at >= cutoff]
            order_ids.extend(fresh[: polling.batch_size])
            self._next_due[(key, "fresh")] = now + polling.every_minutes * 60
        if due_stale:
            stale = [erp_order_id for erp_order_id, created_at in rows if created_at < cutoff]
            order_ids.extend(stale[: polling.batch_size])
            self._next_due[(key, "stale")] = now + polling.older_every_hours * 3600

        if self._lock is None:
            self._sweeper.run(erp_instance_id, order_ids)
            return
        with self._lock.try_acquire(key) as acquired:
            if not acquired:
                log.info(
                    "skip erp_instance_id=%s — already being swept by another worker replica",
                    erp_instance_id,
                )
                return
            self._sweeper.run(erp_instance_id, order_ids)
