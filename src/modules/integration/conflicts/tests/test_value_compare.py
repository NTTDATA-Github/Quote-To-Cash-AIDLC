"""Pure two-sided value comparator (ADR-0027 step 2)."""

from __future__ import annotations

from src.modules.integration.conflicts.domain.value_compare import compare_order_values


def test_detects_a_quantity_difference() -> None:
    canonical = [
        {"product_key": "GEAR", "quantity": 5, "unit_price": {"amount": "99.00", "currency": "USD"}}
    ]
    erp = [{"product_key": "GEAR", "quantity": "4", "unit_price": "99.00"}]
    assert compare_order_values(canonical, erp) == [
        {"field": "Quantity · GEAR", "platform": "5", "erp": "4"}
    ]


def test_detects_a_unit_price_difference() -> None:
    canonical = [
        {
            "product_key": "ANVIL",
            "quantity": 1,
            "unit_price": {"amount": "20.00", "currency": "USD"},
        }
    ]
    erp = [{"product_key": "ANVIL", "quantity": "1", "unit_price": "19.99"}]
    assert compare_order_values(canonical, erp) == [
        {"field": "Unit price · ANVIL", "platform": "20", "erp": "19.99"}
    ]


def test_formatting_only_differences_are_not_conflicts() -> None:
    canonical = [
        {
            "product_key": "GEAR",
            "quantity": "5.0",
            "unit_price": {"amount": "99", "currency": "USD"},
        }
    ]
    erp = [{"product_key": "GEAR", "quantity": "5", "unit_price": "99.00"}]
    assert compare_order_values(canonical, erp) == []


def test_lines_only_on_one_side_are_ignored() -> None:
    canonical = [{"product_key": "X", "quantity": 1}]
    erp = [{"product_key": "Y", "quantity": 2}]
    assert compare_order_values(canonical, erp) == []
