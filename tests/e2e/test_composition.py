"""The composition root adopts an ERP sales order and the reseller projection shows it."""

from __future__ import annotations

import os
from decimal import Decimal

from src.composition import build_container
from src.modules.integration.erp.application.ports import ErpPartnerOrderLine
from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.erp_instances.domain.models import ErpInstance
from src.modules.reference.tenancy.domain.models import BindingStatus, TenantErpInstanceBinding
from src.modules.sales.ordering.domain.aggregate import Order, OrderLine
from src.shared.config import get_settings
from src.shared.types import BindingId, ErpInstanceId, OrderId, TenantId


def test_container_observes_an_erp_order() -> None:
    os.environ["ODOO_SECRET"] = "local-secret"
    container = build_container()

    conn = ErpInstanceId("conn_odoo_local")
    container.erp_instances.add(
        ErpInstance(
            erp_instance_id=conn,
            erp_type="ODOO",
            label="Local Odoo",
            base_url="http://odoo:8069",
            credentials={"database": "odoo", "username": "admin"},
            secret_ref="env:ODOO_SECRET",
        )
    )
    container.bindings.add(
        TenantErpInstanceBinding(
            binding_id=BindingId("bind_demo"),
            tenant_id=TenantId("tnt_demo"),
            erp_instance_id=conn,
            erp_customer_id="CUST-1",
            status=BindingStatus.VERIFIED,
        )
    )

    order_id = container.order_service.observe_erp_order(
        tenant_id=TenantId("tnt_demo"),
        erp_instance_id=str(conn),
        erp_order_id="S00042",
        client_reference="S00042",
        lines=[ErpPartnerOrderLine(product_key="ANVIL", quantity="2", unit_price="19.99")],
        subsidiary_id="sub_demo",
    )
    container.bus.run_until_empty()

    view = container.projections.get_reseller_view("tnt_demo", order_id)
    assert view is not None
    assert view.status == "SENT_TO_ERP"
    assert view.lines[0].product_key == "ANVIL"


def test_a_real_delivery_through_the_wired_check_recorder_records_sending_passed(
    monkeypatch,
) -> None:
    """BE-12: a wiring bug in `composition.py`'s `check_recorder` lambda (the earlier
    `ErpInstanceId(eid)` `NameError`) would only ever surface the moment a real delivery
    actually fires it — exercise that path end to end, not just that the container builds.

    `monkeypatch` restores `ERP_ADAPTER_MODE` after the test; `get_settings` is still
    `lru_cache`d process-wide, so its cache must be cleared both to pick this up and again
    on teardown, or a later test reading `get_settings()` would silently see "stub" too."""
    monkeypatch.setenv("ERP_ADAPTER_MODE", "stub")  # StubErpAdapter — no live Odoo needed
    get_settings.cache_clear()
    try:
        container = build_container()

        erp_instance = ErpInstanceService(
            container.erp_instances, container.facts, container.secrets, container.erp_probe
        ).register(
            erp_type="ODOO",
            label="Delivery wiring check",
            base_url="http://odoo:8069",
            credentials={"database": "odoo", "username": "admin"},
            secret="not-checked-by-the-stub-adapter",
        )
        container.bindings.add(
            TenantErpInstanceBinding(
                binding_id=BindingId("bind_wiring_check"),
                tenant_id=TenantId("tnt_wiring_check"),
                erp_instance_id=erp_instance.erp_instance_id,
                erp_customer_id="CUST-1",
                status=BindingStatus.VERIFIED,
            )
        )
        order = Order.submit(
            order_id=OrderId("ord_delivery_wiring_check"),
            tenant_id=TenantId("tnt_wiring_check"),
            client_reference="PO-WIRING-1",
            lines=[
                OrderLine(
                    product_key="ANVIL",
                    quantity=Decimal(1),
                    unit_of_measure="each",
                    line_id="line_1",
                )
            ],
            routed_to_erp_instance_id=str(erp_instance.erp_instance_id),
        )
        container.orders.save(order)
        container.drain()

        reloaded = container.erp_instances.get(erp_instance.erp_instance_id)
        assert reloaded is not None
        assert reloaded.checks["sending"].outcome == "passed"
    finally:
        get_settings.cache_clear()  # undo the stub-mode cache entry for later tests
