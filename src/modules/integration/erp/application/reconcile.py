"""ReconcileSweeper — fallback for missed/dropped inbound webhooks.

Runs on a schedule (EventBridge Scheduler). For each known ERP order on a erp_instance it
polls the current native status and applies any resulting canonical transition. Webhooks
are the fast path; this guarantees eventual correctness.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

# reuse the inbound status port shape (order_id, CanonicalStatus)
from src.modules.sales.ordering.application.adapters import StatusApplyResult

from ..domain.status_mapping import map_native_status

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.integration.webhooks_inbound.application.ports import (
        DivergenceSink,
        OrderLocator,
        OrderStatusPort,
    )
    from src.shared.types import ErpInstanceId

    from .ports import ErpAdapter, ErpInstanceResolver, ValueDivergenceSink


class ReconcileSweeper:
    def __init__(
        self,
        *,
        erp_instances: ErpInstanceResolver,
        adapter_for: Callable[[str], ErpAdapter],
        locator: OrderLocator,
        order_status: OrderStatusPort,
        sync_shipments: Callable[[str, list[Any]], None] | None = None,
        sync_invoices: Callable[[str, list[Any]], None] | None = None,
        discover: Callable[[ErpInstanceId], list[str]] | None = None,
        divergences: DivergenceSink | None = None,
        value_divergences: ValueDivergenceSink | None = None,
        status_resolver: Callable[[str, str, dict[str, Any]], Any] | None = None,
    ) -> None:
        self._erp_instances = erp_instances
        self._adapter_for = adapter_for
        self._locator = locator
        self._order_status = order_status
        self._sync_shipments = sync_shipments
        self._sync_invoices = sync_invoices
        self._discover = discover
        self._divergences = divergences
        self._value_divergences = value_divergences
        # (erp_type, erp_instance_id, native_fields) -> CanonicalStatus | None. Defaults to
        # the hardcoded `STATUS_MAPPERS` registry, ignoring the connection id — BE-17 wires
        # in `TypeDocumentService.resolve_canonical_status` so an approved Status Rules
        # document actually drives a real sweep, not just `runStatusTrial`'s preview.
        self._status_resolver = status_resolver or (
            lambda erp_type, _cid, fields: map_native_status(erp_type, fields)
        )

    def run(self, erp_instance_id: ErpInstanceId, erp_order_ids: list[str]) -> int:
        """Poll each ERP order; apply any canonical transition. Returns #transitions applied.

        `discover`, when set, adopts sales orders that already exist in the ERP and adds
        their ids to this sweep.
        """
        if self._discover is not None:
            erp_order_ids = list(dict.fromkeys([*self._discover(erp_instance_id), *erp_order_ids]))
        target = self._erp_instances.resolve(erp_instance_id)
        if target is None:
            return 0
        adapter = self._adapter_for(target.erp_type)
        applied = 0
        for erp_order_id in erp_order_ids:
            native_fields = adapter.fetch_status(target, erp_order_id)
            if native_fields is None:
                continue
            order_id = self._locator.find_order(erp_instance_id, erp_order_id)
            if order_id is None:
                continue
            status = self._status_resolver(target.erp_type, str(erp_instance_id), native_fields)
            if status is not None:
                result = self._order_status.apply_status(order_id, status)
                if result is StatusApplyResult.REJECTED and self._divergences is not None:
                    self._divergences.status_rejected(order_id, status.value)
                applied += 1
            if self._sync_shipments is not None:
                self._sync_shipments(str(order_id), adapter.fetch_shipments(target, erp_order_id))
            if self._sync_invoices is not None:
                self._sync_invoices(str(order_id), adapter.fetch_invoices(target, erp_order_id))
            if self._value_divergences is not None:
                # Capability-gated: only adapters that can read an order's current values
                # (e.g. NetSuite's fetch_order) take part; others are skipped (ADR-0027).
                fetch_order = getattr(adapter, "fetch_order", None)
                erp_order = fetch_order(target, erp_order_id) if fetch_order is not None else None
                if erp_order is not None:
                    self._value_divergences.check(str(order_id), erp_order)
        return applied
