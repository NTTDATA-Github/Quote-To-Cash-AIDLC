"""Operator GraphQL wiring for the Field Mapping chat panel's real extraction (BE-13).

`build_container`'s memory profile wires `StubFieldMappingChatProposer` (no LLM key
needed); this test swaps in the real `LlmFieldMappingChatProposer` over a fake `LlmClient`
to prove the resolver, the domain parsing and the "never writes without accept" rule work
together end to end — not just the deterministic offline stub. Lives under tests/ (not
src/), same reason as test_mapping_graphql.py: it imports the api host layer, which the
import-linter layered contract forbids module code from doing.
"""

from __future__ import annotations

import json
from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.modules.integration.erp.type_document.infrastructure.chat_proposer import (
    LlmFieldMappingChatProposer,
)
from src.shared.config import Settings, get_settings

_SCHEMA = build_operator_schema()

_CONTENT = json.dumps(
    {
        "fields": [
            {
                "id": "f1",
                "direction": "send",
                "target": "Unit price",
                "technical_name": "submit.body.unit_price",
                "transform": "copy",
                "rule": {"from": "list_price"},
                "missing": None,
                "examples": [],
            }
        ],
        "status_rules": [],
        "error_rules": [],
        "retry": {},
    }
)


class FakeLlmClient:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def ask(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.reply


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(
    fake_client: FakeLlmClient, roles: tuple[str, ...] = ("INTEGRATION",)
) -> GraphQLContext:
    container = build_container(_settings())
    container.mapping_chat_proposer = LlmFieldMappingChatProposer(lambda: fake_client)
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=roles, username="test-operator"
    )


_PROPOSE_MUTATION = """
mutation($t:String!,$m:String!){
  proposeFieldMappingChange(erpType:$t, message:$m){
    change { fieldId target oldTransform oldRule newTransform newRule why confidence }
    clarification
  }
}
"""


def test_propose_requires_integration_role() -> None:
    ctx = _context(FakeLlmClient("{}"), roles=())
    result = _SCHEMA.execute_sync(
        _PROPOSE_MUTATION, variable_values={"t": "ODOO", "m": "hi"}, context_value=ctx
    )
    assert result.errors
    assert "INTEGRATION" in result.errors[0].message


def test_propose_returns_a_structured_change_and_writes_nothing() -> None:
    ctx = _context(
        FakeLlmClient(
            json.dumps(
                {
                    "change": {
                        "field_id": "f1",
                        "new_transform": "fixed",
                        "new_rule": {"const": "99.00"},
                        "why": "the message asks for a fixed price",
                        "confidence": 91,
                    }
                }
            )
        )
    )
    save = _SCHEMA.execute_sync(
        'mutation($c:String!){ saveTypeDocumentDraft(erpType:"ODOO", baseVersion:0, contentText:$c)'
        " { saved view { version } } }",
        variable_values={"c": _CONTENT},
        context_value=ctx,
    )
    assert save.errors is None, save.errors
    assert save.data["saveTypeDocumentDraft"]["saved"]
    version_before = save.data["saveTypeDocumentDraft"]["view"]["version"]

    result = _SCHEMA.execute_sync(
        _PROPOSE_MUTATION,
        variable_values={"t": "ODOO", "m": "use a fixed 99.00 for the unit price"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    change = result.data["proposeFieldMappingChange"]["change"]
    assert change == {
        "fieldId": "f1",
        "target": "Unit price",
        "oldTransform": "copy",
        "oldRule": {"from": "list_price"},
        "newTransform": "fixed",
        "newRule": {"const": "99.00"},
        "why": "the message asks for a fixed price",
        "confidence": 91,
    }
    assert result.data["proposeFieldMappingChange"]["clarification"] is None

    # proposing never writes anything — the document is exactly as it was
    after = _SCHEMA.execute_sync(
        "query($t:String!){ typeDocument(erpType:$t){ version } }",
        variable_values={"t": "ODOO"},
        context_value=ctx,
    )
    assert after.data["typeDocument"]["version"] == version_before


def test_propose_returns_a_clarification_for_an_unresolvable_message() -> None:
    ctx = _context(FakeLlmClient(json.dumps({"clarification": "Which field do you mean?"})))
    result = _SCHEMA.execute_sync(
        _PROPOSE_MUTATION,
        variable_values={"t": "ODOO", "m": "make it better somehow"},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    data = result.data["proposeFieldMappingChange"]
    assert data["change"] is None
    assert data["clarification"] == "Which field do you mean?"


def test_apply_field_mapping_chat_change_requires_integration_role() -> None:
    ctx = _context(FakeLlmClient("{}"), roles=())
    result = _SCHEMA.execute_sync(
        'mutation{ applyFieldMappingChatChange(erpType:"ODOO", fieldId:"f1", '
        'newTransform:"fixed", newRule:{}, baseVersion:0){ saved } }',
        context_value=ctx,
    )
    assert result.errors
    assert "INTEGRATION" in result.errors[0].message


def test_apply_field_mapping_chat_change_saves_a_new_draft_version() -> None:
    ctx = _context(FakeLlmClient("{}"))
    save = _SCHEMA.execute_sync(
        'mutation($c:String!){ saveTypeDocumentDraft(erpType:"ODOO", baseVersion:0, contentText:$c)'
        " { view { version } } }",
        variable_values={"c": _CONTENT},
        context_value=ctx,
    )
    base_version = save.data["saveTypeDocumentDraft"]["view"]["version"]

    result = _SCHEMA.execute_sync(
        """
        mutation($v:Int!){
          applyFieldMappingChatChange(
            erpType:"ODOO", fieldId:"f1", newTransform:"fixed", newRule:{const:"99.00"},
            baseVersion:$v
          ){ saved view { version } }
        }
        """,
        variable_values={"v": base_version},
        context_value=ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["applyFieldMappingChatChange"]["saved"]
    assert result.data["applyFieldMappingChatChange"]["view"]["version"] == base_version + 1

    rows = _SCHEMA.execute_sync(
        'query{ fieldMappings(erpType:"ODOO"){ id transform rule } }', context_value=ctx
    )
    field = next(f for f in rows.data["fieldMappings"] if f["id"] == "f1")
    assert field["transform"] == "fixed"
    assert field["rule"] == {"const": "99.00"}


def test_apply_field_mapping_chat_change_rejects_a_stale_base_version() -> None:
    ctx = _context(FakeLlmClient("{}"))
    _SCHEMA.execute_sync(
        'mutation($c:String!){ saveTypeDocumentDraft(erpType:"ODOO", baseVersion:0, contentText:$c)'
        " { view { version } } }",
        variable_values={"c": _CONTENT},
        context_value=ctx,
    )
    result = _SCHEMA.execute_sync(
        'mutation{ applyFieldMappingChatChange(erpType:"ODOO", fieldId:"f1", '
        'newTransform:"fixed", newRule:{const:"X"}, baseVersion:0){ saved } }',
        context_value=ctx,
    )
    assert result.errors
    assert "base_version" in result.errors[0].message
