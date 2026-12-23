"""BE-02: prompt building and reply parsing for the Connections chat box's real extraction
— stdlib only, no LLM involved (see `LlmConnectionOverrideProposer`'s own module for the
thin provider-call wrapper). Mirrors `test_chat_proposal.py`'s shape; a different domain
module, not BE-13's reused, since this is scoped to one connection's own override."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.type_document.domain.connection_override_proposal import (
    OverridableField,
    ProposedFieldOverride,
    available_source_fields,
    build_system_prompt,
    build_user_prompt,
    parse_response,
)
from src.modules.integration.erp.type_document.domain.models import FieldMapping

_SHIPPING = FieldMapping(
    id="f1",
    direction="send",
    target="ShippingCondition",
    technical_name="submit.body.shipping_condition",
    transform="fixed",
    rule={"const": "00"},
    examples=[],
)
_COST_CENTER = FieldMapping(
    id="f2",
    direction="send",
    target="CostCenter",
    technical_name="submit.body.cost_center",
    transform="copy",
    rule={"from": "subsidiary_code"},
    examples=[],
)
_FIELDS = [
    OverridableField(key="f1", field=_SHIPPING),
    OverridableField(key="f2", field=_COST_CENTER),
]
_SOURCES = available_source_fields([o.field for o in _FIELDS])


def test_prompt_builders_mention_fields_scoped_to_this_connection() -> None:
    system = build_system_prompt(_FIELDS, "Acme SAP (EU)", _SOURCES)
    assert "ShippingCondition" in system
    assert "Acme SAP (EU)" in system
    assert "this connection only" in system
    user = build_user_prompt("send 01 for shipping condition", [("user", "hi")], "f1")
    payload = json.loads(user)
    assert payload["message"] == "send 01 for shipping condition"
    assert payload["field_currently_open"] == "f1"


def test_parse_response_extracts_a_fixed_override() -> None:
    text = json.dumps(
        {
            "change": {
                "field_key": "f1",
                "new_transform": "fixed",
                "new_rule": {"const": "01"},
                "why": "the message names 01 as the shipping condition",
                "confidence": 92,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.clarification is None
    assert reply.change == ProposedFieldOverride(
        field_key="f1",
        target="ShippingCondition",
        old_transform="fixed",
        old_rule={"const": "00"},
        new_transform="fixed",
        new_rule={"const": "01"},
        why="the message names 01 as the shipping condition",
        confidence=92,
    )


def test_parse_response_extracts_a_copy_override() -> None:
    text = json.dumps(
        {
            "change": {
                "field_key": "f2",
                "new_transform": "copy",
                "new_rule": {"from": "subsidiary_code"},
                "why": "already named",
                "confidence": 80,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None  # identical to f2's current rule -> no-op clarification
    assert "already mapped" in reply.clarification


def test_parse_response_passes_through_a_clarification() -> None:
    text = json.dumps({"clarification": "What value should it use?"})
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert reply.clarification == "What value should it use?"


def test_parse_response_rejects_a_field_not_mapped_for_this_connection() -> None:
    """A field the operator names that isn't in the merged list is never invented with a
    guessed request path — it's an honest clarification (AC: no fabricated proposal)."""
    text = json.dumps(
        {
            "change": {
                "field_key": "no-such-field",
                "new_transform": "fixed",
                "new_rule": {"const": "01"},
                "why": "x",
                "confidence": 90,
            }
        }
    )
    reply = parse_response(text, _FIELDS, _SOURCES)
    assert reply.change is None
    assert "don't see that field" in reply.clarification


def test_parse_response_rejects_unsupported_transform_as_clarification() -> None:
    text = json.dumps(
        {
            "change": {
                "field_key": "f1",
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
                "field_key": "f2",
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


def test_parse_response_rejects_a_non_object_reply() -> None:
    with pytest.raises(ValueError):
        parse_response("not json at all", _FIELDS, _SOURCES)


def test_parse_response_rejects_a_malformed_change() -> None:
    with pytest.raises(ValueError):
        parse_response(json.dumps({"change": {"field_key": "f1"}}), _FIELDS, _SOURCES)


def test_parse_response_rejects_an_out_of_range_confidence() -> None:
    text = json.dumps(
        {
            "change": {
                "field_key": "f1",
                "new_transform": "fixed",
                "new_rule": {"const": "x"},
                "why": "x",
                "confidence": 150,
            }
        }
    )
    with pytest.raises(ValueError):
        parse_response(text, _FIELDS, _SOURCES)
