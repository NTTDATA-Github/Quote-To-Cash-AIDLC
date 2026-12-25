"""Core BE-08 flows: draft -> approve, stale-version rejection, connection override
precedence, checks, and the live test / status trial sharing `mapping.py`'s evaluation."""

from __future__ import annotations

import json

import pytest

from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.domain.errors import (
    InstanceOverrideNotFound,
    StaleOverride,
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


def test_apply_instance_field_override_creates_a_draft_without_touching_the_type() -> None:
    """BE-02's accept step: proposing (reading `get_merged_fields`) writes nothing; only
    `apply_instance_field_override` does, and only for this connection."""
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")
    assert svc.get_instance_override("conn-1") is None

    updated = svc.apply_instance_field_override(
        "conn-1", "ODOO", "f1", "fixed", {"const": "PO-FIXED"}, base_token=None, author="bot"
    )
    assert updated.status == "draft"
    assert updated.content.field_overrides["f1"].rule == {"const": "PO-FIXED"}

    # the type-level document is unaffected; only this connection sees the override
    assert svc.get_merged_fields("ODOO", None)[0].field.rule == {"from": "po_number"}
    assert svc.get_merged_fields("ODOO", "conn-1")[0].field.rule == {"const": "PO-FIXED"}


def test_apply_instance_field_override_merges_keeping_other_overrides() -> None:
    """Unlike `save_instance_override_draft` (whole-document replace), this touches only
    one key — a second accepted change must not drop the first."""
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")
    existing = {
        "field_overrides": {
            "other-field": {
                "id": "other-field",
                "direction": "send",
                "target": "already_overridden",
                "technical_name": "submit.body.already_overridden",
                "transform": "fixed",
                "rule": {"const": "X"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    svc.save_instance_override_draft("conn-1", "ODOO", json.dumps(existing), "alice")
    base_token = svc.get_instance_override("conn-1").updated_at

    updated = svc.apply_instance_field_override(
        "conn-1", "ODOO", "f1", "fixed", {"const": "Y"}, base_token=base_token, author="bot"
    )
    assert set(updated.content.field_overrides) == {"other-field", "f1"}
    assert updated.content.field_overrides["other-field"].rule == {"const": "X"}
    assert updated.content.field_overrides["f1"].rule == {"const": "Y"}


def test_apply_instance_field_override_rejects_a_stale_base_token() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")
    svc.apply_instance_field_override(
        "conn-1", "ODOO", "f1", "fixed", {"const": "A"}, base_token=None, author="bot"
    )
    with pytest.raises(StaleOverride):
        svc.apply_instance_field_override(
            "conn-1", "ODOO", "f1", "fixed", {"const": "B"}, base_token=None, author="bot"
        )


def test_apply_instance_field_override_rejects_an_unknown_field() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")
    with pytest.raises(TypeDocumentNotFound):
        svc.apply_instance_field_override(
            "conn-1",
            "ODOO",
            "no-such-field",
            "fixed",
            {"const": "X"},
            base_token=None,
            author="bot",
        )


def test_save_instance_override_draft_then_approve_goes_live() -> None:
    svc = _service()
    content = {"field_overrides": {}, "status_rule_overrides": {}}
    draft = svc.save_instance_override_draft("conn-1", "ODOO", json.dumps(content), "alice")
    assert draft.status == "draft"
    assert draft.version == 1

    approved = svc.approve_instance_override("conn-1", draft.version, approver="bob")
    assert approved.status == "live"
    assert approved.version == 1
    assert approved.approved_by == "bob"
    assert svc.get_instance_override("conn-1").status == "live"


def test_approve_instance_override_rejects_an_unknown_version() -> None:
    svc = _service()
    with pytest.raises(InstanceOverrideNotFound):
        svc.approve_instance_override("conn-1", 1, approver="bob")


def test_a_second_draft_is_a_new_version_not_a_replacement() -> None:
    """BE-26: `save_instance_override_draft` always writes a fresh version, so a second
    save can never land on the row an earlier, already-approved version still occupies."""
    svc = _service()
    content = {"field_overrides": {}, "status_rule_overrides": {}}
    first = svc.save_instance_override_draft("conn-1", "ODOO", json.dumps(content), "alice")
    svc.approve_instance_override("conn-1", first.version, approver="bob")

    second = svc.save_instance_override_draft("conn-1", "ODOO", json.dumps(content), "carol")
    assert second.version == first.version + 1
    assert second.status == "draft"
    # the editor sees the new draft; the first version, now live, is untouched
    assert svc.get_instance_override("conn-1") == second


def test_preview_override_examples_replays_saved_examples_against_the_new_rule() -> None:
    svc = _service()
    svc.save_draft("ODOO", json.dumps(_CONTENT), base_version=0, author="alice")
    svc.approve_version("ODOO", 1, approver="bob")

    passing = svc.preview_override_examples("ODOO", "conn-1", "f1", "fixed", {"const": "PO-9"})
    assert len(passing) == 1
    assert passing[0].passed

    failing = svc.preview_override_examples("ODOO", "conn-1", "f1", "fixed", {"const": "OTHER"})
    assert not failing[0].passed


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
