"""Confirms the REAL registry (`build_adapter_registry`) exposes exactly what each old
adapter did (ADR-0015's `capabilities` frozenset, plus the optional `test_connection`/
`fetch_order` methods that aren't on the `ErpAdapter` Protocol) — so the registry swap
changes no caller's view of what an ERP instance can do. Odoo must not gain
`fetch_order`."""

from __future__ import annotations

from src.modules.integration.erp.infrastructure.netsuite_adapter import NetSuiteAdapter
from src.modules.integration.erp.infrastructure.odoo_adapter import OdooAdapter
from src.modules.integration.erp.infrastructure.registry import build_adapter_registry
from src.shared.config import get_settings


def test_netsuite_engine_matches_old_adapter_surface() -> None:
    old, new = NetSuiteAdapter(), build_adapter_registry(get_settings())["NETSUITE"]
    assert new.capabilities == old.capabilities
    for name in ("test_connection", "fetch_order"):
        assert hasattr(new, name) == hasattr(old, name), name
    # MCP-only, never on `ErpAdapter` or the engine — unaffected by registry wiring.
    assert hasattr(old, "list_items") and not hasattr(new, "list_items")
    assert hasattr(old, "list_customers") and not hasattr(new, "list_customers")


def test_odoo_engine_matches_old_adapter_surface() -> None:
    old, new = OdooAdapter(), build_adapter_registry(get_settings())["ODOO"]
    assert new.capabilities == old.capabilities
    assert hasattr(new, "test_connection") == hasattr(old, "test_connection") is True
    assert not hasattr(old, "fetch_order")
    assert not hasattr(new, "fetch_order")
