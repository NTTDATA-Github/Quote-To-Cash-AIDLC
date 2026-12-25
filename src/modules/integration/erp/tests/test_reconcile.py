from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.integration.erp.application.ports import (
    ErpInvoice,
    ErpShipment,
    ErpShipmentLine,
    ErpTarget,
)
from src.modules.integration.erp.application.reconcile import ReconcileSweeper
from src.modules.integration.erp.domain.status_mapping import CanonicalStatus
from src.modules.integration.erp.infrastructure.stub_adapter import StubErpAdapter
from src.modules.integration.webhooks_inbound.infrastructure.memory import InMemoryOrderLocator
from src.modules.sales.ordering.application.adapters import StatusApplyResult
from src.shared.types import ErpInstanceId, OrderId

if TYPE_CHECKING:
    from collections.abc import Iterator

_CONN = ErpInstanceId("conn_1")


class FakeErpInstances:
    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None:
        return ErpTarget(
            erp_type="ODOO",
            base_url="http://odoo",
            credentials={"database": "odoo", "username": "admin"},
            secret="x",
        )


class RecordingStatus:
    def __init__(self) -> None:
        self.applied: list[tuple[str, CanonicalStatus]] = []

    def apply_status(
        self, order_id: OrderId, status: CanonicalStatus, native_value: str = ""
    ) -> StatusApplyResult:
        self.applied.append((order_id, status))
        return StatusApplyResult.APPLIED


def test_reconcile_applies_status_for_known_orders() -> None:
    adapter = StubErpAdapter()
    target = FakeErpInstances().resolve(_CONN)
    assert target is not None
    erp_order_id = adapter.submit(target, {}).erp_order_id  # status seeded as "sale"
    assert erp_order_id is not None

    locator = InMemoryOrderLocator()
    locator.record(_CONN, erp_order_id, OrderId("ord_1"))
    status = RecordingStatus()

    sweeper = ReconcileSweeper(
        erp_instances=FakeErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=status,
    )
    applied = sweeper.run(_CONN, [erp_order_id])

    assert applied == 1
    assert status.applied == [("ord_1", CanonicalStatus.CONFIRMED)]


def test_reconcile_passes_erp_shipments_to_the_sync() -> None:
    adapter = StubErpAdapter()
    target = FakeErpInstances().resolve(_CONN)
    assert target is not None
    erp_order_id = adapter.submit(target, {}).erp_order_id
    assert erp_order_id is not None
    shipment = ErpShipment(
        erp_shipment_id="9",
        lines=(ErpShipmentLine(product_key="ANVIL", quantity="2"),),
        proof_of_delivery="WH/OUT/00009",
    )
    adapter.fetch_shipments = lambda _target, _erp_order_id: [shipment]  # type: ignore[method-assign]

    locator = InMemoryOrderLocator()
    locator.record(_CONN, erp_order_id, OrderId("ord_1"))
    seen: list[tuple[str, list[ErpShipment]]] = []

    sweeper = ReconcileSweeper(
        erp_instances=FakeErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=RecordingStatus(),
        sync_shipments=lambda order_id, shipments: seen.append((order_id, shipments)),
    )
    sweeper.run(_CONN, [erp_order_id])

    assert seen == [("ord_1", [shipment])]


def test_reconcile_passes_erp_invoices_to_the_sync() -> None:
    adapter = StubErpAdapter()
    target = FakeErpInstances().resolve(_CONN)
    assert target is not None
    erp_order_id = adapter.submit(target, {}).erp_order_id
    assert erp_order_id is not None
    invoice = ErpInvoice(
        erp_invoice_id="12",
        lines=(ErpShipmentLine(product_key="ANVIL", quantity="3"),),
        number="INV/2024/00012",
    )
    adapter.fetch_invoices = lambda _target, _erp_order_id: [invoice]  # type: ignore[method-assign]

    locator = InMemoryOrderLocator()
    locator.record(_CONN, erp_order_id, OrderId("ord_1"))
    seen: list[tuple[str, list[ErpInvoice]]] = []

    sweeper = ReconcileSweeper(
        erp_instances=FakeErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=RecordingStatus(),
        sync_invoices=lambda order_id, invoices: seen.append((order_id, invoices)),
    )
    sweeper.run(_CONN, [erp_order_id])

    assert seen == [("ord_1", [invoice])]


class _MixedDetailAdapter(StubErpAdapter):
    """BE-12: `fetch_status_detail` returning a different `ok` for each order in one sweep
    — `True`, then `None` (an order-level problem, says nothing about the connection), then
    `False` (a real connection failure) — to prove `run()` records exactly once per sweep,
    and that a single `False` wins over any number of `True`s/`None`s."""

    def fetch_status_detail(self, target, erp_order_id):
        return None, {"ok_1": True, "ok_2": None, "ok_3": False}[erp_order_id]


def test_reconcile_records_one_check_per_sweep_and_a_failure_wins() -> None:
    adapter = _MixedDetailAdapter()
    locator = InMemoryOrderLocator()
    calls: list[tuple[str, bool, str | None]] = []

    sweeper = ReconcileSweeper(
        erp_instances=FakeErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=RecordingStatus(),
        check_recorder=lambda eid, ok, note: calls.append((eid, ok, note)),
    )
    sweeper.run(_CONN, ["ok_1", "ok_2", "ok_3"])

    assert calls == [(str(_CONN), False, "Status read failed")]


def test_request_tracker_wraps_each_orders_real_adapter_calls() -> None:
    """BE-20: held once per order in the sweep, around that order's own real adapter
    calls — not once for the whole sweep."""
    adapter = StubErpAdapter()
    target = FakeErpInstances().resolve(_CONN)
    assert target is not None
    erp_order_id_1 = adapter.submit(target, {}).erp_order_id
    erp_order_id_2 = adapter.submit(target, {}).erp_order_id
    assert erp_order_id_1 is not None
    assert erp_order_id_2 is not None

    locator = InMemoryOrderLocator()
    locator.record(_CONN, erp_order_id_1, OrderId("ord_1"))
    locator.record(_CONN, erp_order_id_2, OrderId("ord_2"))

    from contextlib import contextmanager

    tracked: list[str] = []

    @contextmanager
    def tracker(erp_instance_id: str) -> Iterator[None]:
        tracked.append(f"enter:{erp_instance_id}")
        yield
        tracked.append(f"exit:{erp_instance_id}")

    sweeper = ReconcileSweeper(
        erp_instances=FakeErpInstances(),
        adapter_for=lambda _t: adapter,
        locator=locator,
        order_status=RecordingStatus(),
        request_tracker=tracker,
    )
    sweeper.run(_CONN, [erp_order_id_1, erp_order_id_2])

    assert tracked == [
        f"enter:{_CONN}",
        f"exit:{_CONN}",
        f"enter:{_CONN}",
        f"exit:{_CONN}",
    ]
