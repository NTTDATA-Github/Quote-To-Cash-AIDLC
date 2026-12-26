"""BE-13: prompt building and reply parsing for the Field Mapping chat panel's real
extraction — stdlib only, no LLM involved (see `LlmFieldMappingChatProposer`'s own module
for the thin provider-call wrapper)."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.type_document.domain.chat_proposal import (
    ProposedFieldChange,
    available_source_fields,
    build_system_prompt,
    build_user_prompt,
    parse_response,
)
from src.modules.integration.erp.type_document.domain.models import FieldMapping

_UNIT_PRICE = FieldMapping(
    id="f1",
    direction="send",
    target="Unit price",
    technical_name="submit.body.unit_price",
    transform="copy",
    rule={"from": "list_price"},
    examples=[],
)
_DISCOUNT = FieldMapping(
    id="f2",
    direction="send",
    target="Discount",
    technical_name="submit.body.discount",
    transform="copy",
    rule={"from": "discount_pct"},
    examples=[],
)
_FIELDS = [_UNIT_PRICE, _DISCOUNT]
_SOURCES = available_source_fields(_FIELDS)


def test_available_source_fields_collects_rule_from_and_example_inputs() -> None:
    field = FieldMapping(
        id="f3",
        direction="send",
        target="Total",
        technical_name="t",
        transform="copy",
        rule={"from": "net_total"},
        examples=[
            {"id": "e1", "label": "l", "inputs": {"qty": "3", "price": "10"}, "expected": "30"}
        ],
    )
    sources = available_source_fields([field])
    assert sources == {"net_total", "qty", "price"}


def test_prompt_builders_mention_fields_and_sources() -> None:
    system = build_system_prompt(_FIELDS, _SOURCES)
    assert "Unit price" in system
    assert "list_price" in system
    user = build_user_prompt("use discount_pct for unit_price", [("user", "hi")], "f1")
    payload = json.loads(user)
    assert payload["message"] == "use discount_pct for unit_price"
    assert payload["field_currently_open"] == "f1"
    assert payload["history"] == [{"role": "user", "text": "hi"}]


def test_parse_response_extracts_a_copy_change() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f1",
                "new_transform": "copy",
                "new_rule": {"from": "discount_pct"},
                "why": "the message names discount_pct as the source",
                "confidence": 92,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.clarification is None
    assert reply.change == ProposedFieldChange(
        field_id="f1",
        target="Unit price",
        old_transform="copy",
        old_rule={"from": "list_price"},
        new_transform="copy",
        new_rule={"from": "discount_pct"},
        why="the message names discount_pct as the source",
        confidence=92,
    )


def test_parse_response_extracts_a_fixed_change() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f2",
                "new_transform": "fixed",
                "new_rule": {"const": 0},
                "why": "always zero per the message",
                "confidence": 85,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is not None
    assert reply.change.new_rule == {"const": 0}


def test_parse_response_passes_through_a_clarification() -> None:
    text = json.dumps({"clarification": "Which field do you mean?"})
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert reply.clarification == "Which field do you mean?"


def test_parse_response_tolerates_surrounding_prose() -> None:
    text = 'Sure thing:\n{"clarification": "not sure"}\nhope that helps!'
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.clarification == "not sure"


def test_parse_response_rejects_unknown_field_as_clarification_not_exception() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "nope",
                "new_transform": "copy",
                "new_rule": {"from": "list_price"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert reply.clarification is not None


def test_parse_response_falls_back_to_the_open_field_when_the_model_names_no_real_field() -> None:
    """BE-29: the turn-5 failure BE-24 live-verified — the model returns a `field_id` that
    matches nothing, on a message about the field the UI has kept open the whole time."""
    text = json.dumps(
        {
            "change": {
                "field_id": "not-a-real-field-id",
                "new_transform": "copy",
                "new_rule": {"from": "discount_pct"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES, open_field_id="f1")
    assert reply.clarification is None
    assert reply.change is not None
    assert reply.change.field_id == "f1"


def test_parse_response_prefers_the_models_own_field_over_the_open_one() -> None:
    """A valid id for a DIFFERENT field still wins — the open field is a fallback, never an
    override, since the message may genuinely be about another field."""
    text = json.dumps(
        {
            "change": {
                "field_id": "f2",
                "new_transform": "copy",
                "new_rule": {"from": "list_price"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES, open_field_id="f1")
    assert reply.change is not None
    assert reply.change.field_id == "f2"


def test_parse_response_rejects_unsupported_transform_as_clarification() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f1",
                "new_transform": "lookup",
                "new_rule": {"table": "x"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert "lookup" in reply.clarification


def test_parse_response_rejects_unknown_source_field_as_clarification() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f1",
                "new_transform": "copy",
                "new_rule": {"from": "made_up_field"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert "made_up_field" in reply.clarification


def test_parse_response_flags_a_no_op_as_clarification() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f1",
                "new_transform": "copy",
                "new_rule": {"from": "list_price"},  # identical to f1's current rule
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert "already mapped" in reply.clarification


def test_parse_response_rejects_a_non_object_reply() -> None:
    with pytest.raises(ValueError):
        parse_response("not json at all", _FIELDS, _SOURCES)


def test_parse_response_rejects_a_malformed_change() -> None:
    with pytest.raises(ValueError):
        parse_response(json.dumps({"change": {"field_id": "f1"}}), _FIELDS, _SOURCES)


def test_parse_response_rejects_an_out_of_range_confidence() -> None:
    text = json.dumps(
        {
            "change": {
                "field_id": "f1",
                "new_transform": "fixed",
                "new_rule": {"const": "x"},
                "why": "x",
                "confidence": 150,
            }
        }
    )
    with pytest.raises(ValueError):
        parse_response(text, _FIELDS, _SOURCES)
