"""Reconcile scheduler — periodically sweeps each erp_instance for missed webhook updates."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.integration.erp.application.reconcile import ReconcileSweeper
    from src.shared.types import ErpInstanceId

    from .erp_instance_lock import ErpInstanceLock

log = logging.getLogger(__name__)


class ReconcileScheduler:
    def __init__(
        self,
        sweeper: ReconcileSweeper,
        erp_instances_provider: Callable[[], list[ErpInstanceId]],
        open_orders_provider: Callable[[ErpInstanceId], list[str]],
        interval_seconds: int,
        lock: ErpInstanceLock | None = None,
    ) -> None:
        self._sweeper = sweeper
        self._erp_instances_provider = erp_instances_provider
        self._open_orders_provider = open_orders_provider
        self._interval = interval_seconds
        # None (default) = no locking — fine for a single replica (tests, local dev).
        # A real `PostgresErpInstanceLock` is what makes running >1 `worker` replica safe.
        self._lock = lock

    def run_forever(self) -> None:  # pragma: no cover - long-running loop
        while True:
            self.run_once()
            time.sleep(self._interval)

    def run_once(self) -> None:
        for erp_instance_id in self._erp_instances_provider():
            try:
                self._sweep_one(erp_instance_id)
            except Exception:
                # unreachable ERP) must not stop the sweep for every other erp_instance,
                # or kill this loop until the next scheduler restart.
                log.exception("reconcile sweep failed for erp_instance_id=%s", erp_instance_id)

    def _sweep_one(self, erp_instance_id: ErpInstanceId) -> None:
        if self._lock is None:
            self._sweeper.run(erp_instance_id, self._open_orders_provider(erp_instance_id))
            return
        with self._lock.try_acquire(str(erp_instance_id)) as acquired:
            if not acquired:
                log.info(
                    "skip erp_instance_id=%s — already being swept by another worker replica",
                    erp_instance_id,
                )
                return
            self._sweeper.run(erp_instance_id, self._open_orders_provider(erp_instance_id))
