"""Confirms the REAL registry (`build_adapter_registry`) exposes exactly the surface ADR-0015
(the `capabilities` frozenset) and the hand-written adapters it replaced (BE-15, both since
deleted) called for: the optional `test_connection`/`fetch_order` methods that aren't on the
`ErpAdapter` Protocol. Odoo must not gain `fetch_order`.

`list_items`/`list_customers` (BE-15) are capability-gated the same way — profile-driven, so
they show up on whichever instance loads a profile that declares them, registry's own NETSUITE
adapter included. That's harmless: they're not on the `ErpAdapter` Protocol and no production
delivery/reconcile code calls them via `getattr`, the same "declared but unused" shape
`fetch_order` already had before this ticket. `scripts/mcp_erp.py` is simply the one caller."""

from __future__ import annotations

from src.modules.integration.erp.infrastructure.registry import (
    _LEGACY_CAPABILITIES,
    build_adapter_registry,
)
from src.shared.config import get_settings


def test_netsuite_engine_surface() -> None:
    adapter = build_adapter_registry(get_settings())["NETSUITE"]
    assert adapter.capabilities == _LEGACY_CAPABILITIES
    assert hasattr(adapter, "test_connection")
    assert hasattr(adapter, "fetch_order")
    assert hasattr(adapter, "list_items")
    assert hasattr(adapter, "list_customers")


def test_odoo_engine_surface() -> None:
    adapter = build_adapter_registry(get_settings())["ODOO"]
    assert adapter.capabilities == _LEGACY_CAPABILITIES
    assert hasattr(adapter, "test_connection")
    assert not hasattr(adapter, "fetch_order")
    # Odoo's profile declares neither — it never had these (only NetSuite's hand-written
    # adapter did, the one `scripts/mcp_erp.py` actually needs them for).
    assert not hasattr(adapter, "list_items")
    assert not hasattr(adapter, "list_customers")
