"""Operator GraphQL wiring for BE-03's top-nav "Search or ask" box — the literal search
half. `globalSearch` ranks matches across orders, connections, subsidiaries, resellers
and open conflicts (FE-06 navigates to whichever one the operator picks).

Lives under tests/ (not under src/) for the same reason as test_conflicts_graphql.py:
imports the api host layer, which the import-linter layered contract forbids module
code from doing.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.modules.integration.conflicts.domain.models import Resolution
from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.sales.ordering.domain.models import OrderLine
from src.shared.config import Settings, get_settings
from src.shared.erp_probe.stub import StubErpProbe
from src.shared.types import TenantId

_SCHEMA = build_operator_schema()


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(container, username: str = "alice") -> GraphQLContext:
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=("ORDER_OPS", "ADMIN"), username=username
    )


def _search(container, ctx: GraphQLContext, query: str):
    result = _SCHEMA.execute_sync(
        """
        query($q: String!) { globalSearch(query: $q) { entityType id title subtitle } }
        """,
        variable_values={"q": query},
        context_value=ctx,
    )
    assert not result.errors, result.errors
    return result.data["globalSearch"]


def test_blank_query_returns_no_results() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")

    assert _search(container, ctx, "") == []
    assert _search(container, ctx, "   ") == []


def test_finds_an_order_by_its_client_reference() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")
    line = OrderLine(product_key="ANVIL", quantity=Decimal(1), unit_of_measure="EA", line_id="l1")
    order_id = container.order_service.submit_order(
        tenant_id=TenantId("tnt_demo"),
        client_reference="PO-42-SPECIAL",
        lines=[line],
        quote_id="",
        subsidiary_id="sub_1",
        end_customer_name="Acme",
        ship_to="1 Main St",
        routed_to_erp_instance_id="conn_1",
    )
    container.drain()

    results = _search(container, ctx, "PO-42-SPECIAL")
    assert {"entityType": "order", "id": str(order_id), "title": "PO-42-SPECIAL"}.items() <= {
        "entityType": results[0]["entityType"],
        "id": results[0]["id"],
        "title": results[0]["title"],
    }.items()
    assert results[0]["subtitle"] == "Order · Acme Resellers"


def test_finds_a_connection_by_its_label() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_service = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, StubErpProbe()
    )
    instance = erp_service.register(
        erp_type="odoo",
        label="EU Odoo Sandbox",
        base_url="https://odoo.example.com",
        credentials={},
        secret=None,
    )

    results = _search(container, ctx, "EU Odoo")
    assert len(results) == 1
    assert results[0] == {
        "entityType": "connection",
        "id": str(instance.erp_instance_id),
        "title": "EU Odoo Sandbox",
        "subtitle": f"Connection · {instance.erp_type}",
    }


def test_finds_a_subsidiary_by_its_name() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    subsidiary = container.quote_service.create_subsidiary(
        name="Northwind Traders", country="US", language="en"
    )

    results = _search(container, ctx, "northwind")
    assert len(results) == 1
    assert results[0] == {
        "entityType": "subsidiary",
        "id": subsidiary.subsidiary_id,
        "title": "Northwind Traders",
        "subtitle": "Subsidiary · US",
    }


def test_finds_a_reseller_by_its_name() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo"), "Acme Resellers")

    results = _search(container, ctx, "Acme")
    assert {
        "entityType": "reseller",
        "id": "tnt_demo",
        "title": "Acme Resellers",
        "subtitle": "Reseller",
    } in results


def test_finds_an_open_conflict_and_excludes_a_resolved_one() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    line = OrderLine(product_key="ANVIL", quantity=Decimal(1), unit_of_measure="EA", line_id="l1")
    open_order_id = container.order_service.submit_order(
        tenant_id=TenantId("tnt_demo"),
        client_reference="PO-1",
        lines=[line],
        quote_id="",
        subsidiary_id="sub_1",
        end_customer_name="Acme",
        ship_to="1 Main St",
        routed_to_erp_instance_id="conn_1",
    )
    resolved_order_id = container.order_service.submit_order(
        tenant_id=TenantId("tnt_demo"),
        client_reference="PO-2",
        lines=[line],
        quote_id="",
        subsidiary_id="sub_1",
        end_customer_name="Acme",
        ship_to="1 Main St",
        routed_to_erp_instance_id="conn_1",
    )
    container.drain()
    open_conflict = container.conflicts.record_failure(
        tenant_id="tnt_demo",
        order_id=str(open_order_id),
        reason_code="erp_rejected",
        reason="customer on hold",
        terminal=True,
    )
    resolved_conflict = container.conflicts.record_failure(
        tenant_id="tnt_demo",
        order_id=str(resolved_order_id),
        reason_code="erp_rejected",
        reason="customer on hold",
        terminal=True,
    )
    container.conflicts.resolve(
        resolved_conflict.conflict_id,
        resolution=Resolution.DISMISS,
        note="handled",
        performed_by="alice",
    )

    results = _search(container, ctx, "customer on hold")
    ids = {r["id"] for r in results}
    assert open_conflict.conflict_id in ids
    assert resolved_conflict.conflict_id not in ids
    found = next(r for r in results if r["id"] == open_conflict.conflict_id)
    assert found["entityType"] == "conflict"
    assert found["subtitle"] == f"Conflict · order {open_order_id}"


def test_results_are_ranked_exact_match_first() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    container.resellers.upsert(TenantId("tnt_demo_1"), "Acme")
    container.resellers.upsert(TenantId("tnt_demo_2"), "The Acme Partnership")

    results = _search(container, ctx, "Acme")
    assert results[0]["title"] == "Acme"
