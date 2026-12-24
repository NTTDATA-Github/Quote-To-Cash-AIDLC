"""Pure PO-extraction logic (BE-14's PO-in): prompt building + response parsing/
validation, offline — no network, mirroring mapping's own `test_proposal.py` split."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from src.modules.sales.quoting.domain.models import QuoteLine
from src.modules.sales.quoting.domain.po_extraction import build_system_prompt, parse_response
from src.shared.money import Money


def _line(product_key: str, name: str = "") -> QuoteLine:
    return QuoteLine(product_key=product_key, unit_price=Money(Decimal("1.00"), "USD"), name=name)


def test_build_system_prompt_lists_quoted_products_and_forbids_price() -> None:
    prompt = build_system_prompt([_line("ANVIL", "Anvil"), _line("SPROCKET")])
    assert "ANVIL: Anvil" in prompt
    assert "SPROCKET: SPROCKET" in prompt
    assert "Never extract, infer, or report a price" in prompt


def test_parse_response_matches_a_valid_product_key() -> None:
    reply = json.dumps(
        {
            "po_number": "PO-9981",
            "lines": [
                {
                    "product_key": "ANVIL",
                    "description": "Anvil x5",
                    "quantity": "5",
                    "confidence": 97,
                }
            ],
        }
    )
    po_number, lines = parse_response(reply, valid_product_keys={"ANVIL"})
    assert po_number == "PO-9981"
    assert len(lines) == 1
    assert lines[0].product_key == "ANVIL"
    assert lines[0].matched is True
    assert lines[0].confidence == 97


def test_parse_response_flags_an_unmatched_line_instead_of_dropping_it() -> None:
    """An unmatched line must survive in the draft (flagged), never disappear — silently
    dropping it would under-order invisibly."""
    reply = json.dumps(
        {
            "po_number": "PO-1",
            "lines": [
                {
                    "product_key": None,
                    "description": "Widget, qty 3",
                    "quantity": "3",
                    "confidence": 20,
                }
            ],
        }
    )
    po_number, lines = parse_response(reply, valid_product_keys={"ANVIL"})
    assert len(lines) == 1
    assert lines[0].product_key is None
    assert lines[0].matched is False
    assert lines[0].description == "Widget, qty 3"


def test_parse_response_rejects_a_hallucinated_product_key() -> None:
    """The model naming a product_key that isn't actually on any quote must not be
    trusted at face value — treated the same as no match, not as a real one."""
    reply = json.dumps(
        {
            "po_number": "PO-1",
            "lines": [
                {
                    "product_key": "MADE_UP_SKU",
                    "description": "Something",
                    "quantity": "1",
                    "confidence": 90,
                }
            ],
        }
    )
    po_number, lines = parse_response(reply, valid_product_keys={"ANVIL"})
    assert lines[0].product_key is None
    assert lines[0].matched is False


def test_parse_response_raises_on_missing_lines_key() -> None:
    with pytest.raises(ValueError, match="missing 'lines'"):
        parse_response(json.dumps({"po_number": "PO-1"}), valid_product_keys=set())


def test_parse_response_raises_on_confidence_out_of_range() -> None:
    reply = json.dumps(
        {
            "po_number": "PO-1",
            "lines": [
                {"product_key": "ANVIL", "description": "x", "quantity": "1", "confidence": 150}
            ],
        }
    )
    with pytest.raises(ValueError, match="confidence must be 0-100"):
        parse_response(reply, valid_product_keys={"ANVIL"})


def test_parse_response_extracts_the_json_object_even_with_surrounding_prose() -> None:
    reply = f'Sure thing!\n{json.dumps({"po_number": "PO-1", "lines": []})}\nDone.'
    po_number, lines = parse_response(reply, valid_product_keys=set())
    assert po_number == "PO-1"
    assert lines == []


def test_parse_response_raises_when_no_json_object_present() -> None:
    with pytest.raises(ValueError, match="did not return a JSON object"):
        parse_response("not json at all", valid_product_keys=set())
