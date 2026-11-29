from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from src.composition import _matched_lines
from src.modules.sales.ordering.domain.models import OrderLine


@dataclass
class _FakeOrder:
    lines: list[OrderLine]


@dataclass(frozen=True)
class _Item:
    product_key: str
    quantity: str


def _line(product_key: str, quantity: str, line_id: str) -> OrderLine:
    return OrderLine(
        product_key=product_key, quantity=Decimal(quantity), unit_of_measure="each", line_id=line_id
    )


def test_single_line_per_sku_behaves_as_before() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a")])

    matched = _matched_lines(order, [_Item("ANVIL", "5")], already_allocated={})

    assert matched == [{"line_id": "line_a", "quantity": "5"}]


def test_unknown_sku_is_skipped() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a")])

    matched = _matched_lines(order, [_Item("ROCKET", "1")], already_allocated={})

    assert matched == []


def test_two_lines_sharing_a_sku_split_a_single_shipment_in_line_order() -> None:
    """The bug: a backorder split into line_a (qty 5) and line_b (qty 3) of the same SKU
    used to send all 8 shipped units to line_a alone, since the old code matched by
    product_key and always took the first line. The fix must split 5/3 across both."""
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "8")], already_allocated={})

    assert matched == [
        {"line_id": "line_a", "quantity": "5"},
        {"line_id": "line_b", "quantity": "3"},
    ]


def test_partial_shipment_fills_the_first_line_before_touching_the_second() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "4")], already_allocated={})

    assert matched == [{"line_id": "line_a", "quantity": "4"}]


def test_already_allocated_quantity_from_a_prior_document_is_respected() -> None:
    """line_a (qty 5) already has 5 shipped from an earlier ERP document (tracked via
    order.shipped_qty_by_line, passed in as already_allocated) - a new document for the
    same SKU must skip straight to line_b instead of re-filling line_a past its own
    ordered quantity."""
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(
        order, [_Item("ANVIL", "3")], already_allocated={"line_a": Decimal("5")}
    )

    assert matched == [{"line_id": "line_b", "quantity": "3"}]


def test_overflow_past_every_matching_lines_ordered_quantity_lands_on_the_last_line() -> None:
    order = _FakeOrder(lines=[_line("ANVIL", "5", "line_a"), _line("ANVIL", "3", "line_b")])

    matched = _matched_lines(order, [_Item("ANVIL", "10")], already_allocated={})

    assert matched == [
        {"line_id": "line_a", "quantity": "5"},
        {"line_id": "line_b", "quantity": "5"},
    ]
