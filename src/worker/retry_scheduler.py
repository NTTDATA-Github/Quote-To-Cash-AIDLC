"""RetryScheduler — periodic driver for `RetrySweeper` (BE-28).

Same split as `ReconcileScheduler`/`ReconcileSweeper`: this is the postgres-only, worker-
side timing + SQL scan; `RetrySweeper` itself is profile-agnostic application logic. Much
simpler than reconcile's own scheduler — one global "which orders are due" scan, no
per-connection polling tiers (a schedule's own `schedule_minutes`/`then_every_minutes` is
already the per-erp_type cadence; nothing here needs a second one).
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.integration.erp.application.retry_sweep import RetrySweeper

log = logging.getLogger(__name__)


class RetryScheduler:
    def __init__(
        self,
        sweeper: RetrySweeper,
        due_order_ids_provider: Callable[[], list[str]],
        interval_seconds: float,
    ) -> None:
        self._sweeper = sweeper
        self._due_order_ids_provider = due_order_ids_provider
        self._interval = interval_seconds

    def run_forever(self) -> None:  # pragma: no cover - long-running loop
        while True:
            self.run_once()
            time.sleep(self._interval)

    def run_once(self) -> None:
        try:
            due = self._due_order_ids_provider()
        except Exception:
            log.exception("retry sweep: failed to fetch due order ids")
            return
        if not due:
            return
        try:
            self._sweeper.run(due)
        except Exception:
            # One order's own redrive failing is caught inside `RetrySweeper.run` itself;
            # this is the outer net for anything that isn't (a DB connection drop mid-scan,
            # say) — must not kill this loop until the next worker restart.
            log.exception("retry sweep iteration failed")
