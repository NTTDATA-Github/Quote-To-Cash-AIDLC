"""Core BE-08 flows: draft -> approve, stale-version rejection, connection override
precedence, checks, and the live test / status trial sharing `mapping.py`'s evaluation."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.domain.errors import (
    StaleVersion,
    TypeDocumentNotFound,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)

_CONTENT = {
    "fields": [
        {
            "id": "f1",
            "direction": "send",
            "target": "customer_po",
            "technical_name": "submit.body.po_number",
            "transform": "copy",
            "rule": {"from": "po_number"},
            "missing": None,
            "examples": [
                {"id": "ex1", "label": "basic", "inputs": {"po_number": "PO-9"}, "expected": "PO-9"}
            ],
        }
    ],
    "status_rules": [
        {
            "id": "r1",
            "name": "confirmed",
            "when": {"status": ["open"]},
            "then": "CONFIRMED",
            "why": "",
        },
        {"id": "r2", "name": "closed", "when": {"status": ["done"]}, "then": "CLOSED", "why": ""},
    ],
    "error_rules": [],
    "retry": {},
}


def _service() -> TypeDocumentService:
    return TypeDocumentService(MemoryTypeDocumentRepository(), MemoryInstanceOverrideRepository())


def test_save_draft_then_approve_goes_live() -> None:
    svc = _service()
    result = svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    assert result.saved, result.checks
    assert result.view.version == 1
    assert result.view.status == "draft"

    view = svc.approve_version("ODOO", 1, approver="bob")
    assert view.status == "live"
    assert view.version == 1


def test_stale_base_version_rejected() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    with pytest.raises(StaleVersion):
        svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")


def test_invalid_json_fails_the_syntax_check_and_is_not_saved() -> None:
    svc = _service()
    result = svc.save_draft("ODOO", "{not json", base_version=0, author="alice")
    assert not result.saved
    syntax = next(c for c in result.checks if c.id == "syntax")
    assert syntax.state == "fail"


def test_connection_override_takes_precedence_for_same_field() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")

    override_content = {
        "field_overrides": {
            "f1": {
                "id": "f1",
                "direction": "send",
                "target": "customer_po",
                "technical_name": "submit.body.po_number",
                "transform": "fixed",
                "rule": {"const": "OVERRIDDEN"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    svc.save_instance_override_draft("conn-1", "ODOO", json.dumps(override_content), "alice")

    rows = svc.get_merged_fields("ODOO", "conn-1")
    assert len(rows) == 1
    assert rows[0].field.rule == {"const": "OVERRIDDEN"}
    assert rows[0].connection_id == "conn-1"
    assert rows[0].replaces == "f1"

    # no connection_id -> the type-level mapping, unaffected
    rows_type_only = svc.get_merged_fields("ODOO", None)
    assert rows_type_only[0].field.rule == {"from": "po_number"}


def test_examples_check_runs_the_real_mapping_path() -> None:
    svc = _service()
    result = svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    examples = next(c for c in result.checks if c.id == "examples")
    assert examples.state == "pass"


def test_apply_field_change_saves_a_new_draft_version() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")

    result = svc.apply_field_change(
        "ODOO", "f1", "fixed", {"const": "PO-FIXED"}, base_version=1, author="bot"
    )
    assert result.saved, result.checks
    assert result.view.version == 2

    rows = svc.get_merged_fields("ODOO", None)
    changed = next(r for r in rows if r.field.id == "f1")
    assert changed.field.transform == "fixed"
    assert changed.field.rule == {"const": "PO-FIXED"}


def test_apply_field_change_rejects_a_stale_base_version() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    with pytest.raises(StaleVersion):
        svc.apply_field_change("ODOO", "f1", "fixed", {"const": "X"}, base_version=0, author="bot")


def test_apply_field_change_rejects_an_unknown_field() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    with pytest.raises(TypeDocumentNotFound):
        svc.apply_field_change(
            "ODOO", "no-such-field", "fixed", {"const": "X"}, base_version=1, author="bot"
        )


def test_status_trial_traces_first_match_wins() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")

    trial = svc.run_status_trial("ODOO", None, {"status": "done"})
    assert trial.outcome == "CLOSED"
    assert trial.matched_rule_id == "r2"
    assert trial.trace == [("r1", "no_match"), ("r2", "matched")]


def test_live_test_shares_the_real_mapping_path() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    result = svc.run_live_test("ODOO", None, "f1", {"po_number": "PO-123"})
    assert result.value == "PO-123"
    assert result.error is None
