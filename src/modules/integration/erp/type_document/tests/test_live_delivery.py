"""BE-17: the live-only accessors `TypeDocumentService` exposes for real delivery, as
opposed to the draft-aware `get_merged_fields`/`get_merged_status_rules` the editor and
`runFieldMappingTest`/`runStatusTrial` use. The one rule under test throughout: an
unapproved draft — type-level or a connection's own override — must never reach these.
"""

from __future__ import annotations

import json

from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
)
from src.shared.canonical_status import CanonicalStatus

_FIELDS_CONTENT = {
    "fields": [
        {
            "id": "f1",
            "direction": "send",
            "target": "customer_po",
            "technical_name": "submit.body.po_number",
            "transform": "copy",
            "rule": {"from": "po_number"},
            "missing": None,
            "examples": [],
        },
        {
            "id": "f2",
            "direction": "read",
            "target": "native status",
            "technical_name": "fetch_status.body.status",
            "transform": "copy",
            "rule": {"from": "status"},
            "missing": None,
            "examples": [],
        },
    ],
    "status_rules": [],
    "error_rules": [],
    "retry": {},
}

_STATUS_CONTENT = {
    "fields": [],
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


def _approve(svc: TypeDocumentService, erp_type: str, content: dict) -> None:
    svc.save_draft(erp_type, json.dumps(content), base_version=0, author="alice")
    svc.approve_version(erp_type, 1, approver="bob")


# ---------- get_live_fields ----------


def test_get_live_fields_only_direction_send() -> None:
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    rows = svc.get_live_fields("ODOO", None)
    assert [f.id for f in rows] == ["f1"]


def test_get_live_fields_ignores_a_pending_draft() -> None:
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    # A second draft, never approved, must not change what delivery sees.
    svc.save_draft(
        "ODOO",
        json.dumps({**_FIELDS_CONTENT, "fields": []}),
        base_version=1,
        author="alice",
    )
    rows = svc.get_live_fields("ODOO", None)
    assert [f.id for f in rows] == ["f1"]


def test_get_live_fields_with_no_document_is_empty() -> None:
    svc = _service()
    assert svc.get_live_fields("SAP", None) == []


def test_live_override_patches_only_that_connection() -> None:
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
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
    override = svc.save_instance_override_draft(
        "conn-a", "ODOO", json.dumps(override_content), "alice"
    )
    svc.approve_instance_override("conn-a", override.version, "bob")

    rows_a = svc.get_live_fields("ODOO", "conn-a")
    assert rows_a[0].rule == {"const": "OVERRIDDEN"}

    # a different connection of the same erp_type, no override of its own
    rows_b = svc.get_live_fields("ODOO", "conn-b")
    assert rows_b[0].rule == {"from": "po_number"}

    # no connection at all -> the type-level mapping
    rows_type = svc.get_live_fields("ODOO", None)
    assert rows_type[0].rule == {"from": "po_number"}


def test_live_override_ignores_its_own_pending_draft() -> None:
    """A connection's override draft is its own version row (BE-26), never the one real
    delivery reads — with no live version yet for this connection, that means falling
    back to the type-level mapping while the draft is pending, not serving its content."""
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    override_content = {
        "field_overrides": {
            "f1": {
                "id": "f1",
                "direction": "send",
                "target": "customer_po",
                "technical_name": "submit.body.po_number",
                "transform": "fixed",
                "rule": {"const": "SHOULD_NOT_APPLY"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    svc.save_instance_override_draft("conn-a", "ODOO", json.dumps(override_content), "alice")
    # never approved
    rows = svc.get_live_fields("ODOO", "conn-a")
    assert rows[0].rule == {"from": "po_number"}


def test_editing_a_new_draft_does_not_clobber_the_live_override() -> None:
    """BE-26's own bug: before the draft/live split, saving a second draft overwrote the
    single override row outright, so the connection's already-approved, live override
    vanished from real delivery the instant someone started editing it — reverting to the
    type-level mapping until the new draft was itself approved. The live version must
    keep applying, completely unaffected, for as long as the new draft stays unapproved."""
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    first_draft = {
        "field_overrides": {
            "f1": {
                "id": "f1",
                "direction": "send",
                "target": "customer_po",
                "technical_name": "submit.body.po_number",
                "transform": "fixed",
                "rule": {"const": "LIVE_VALUE"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    override = svc.save_instance_override_draft("conn-a", "ODOO", json.dumps(first_draft), "alice")
    svc.approve_instance_override("conn-a", override.version, "bob")
    assert svc.get_live_fields("ODOO", "conn-a")[0].rule == {"const": "LIVE_VALUE"}

    # Someone now starts editing a brand-new draft for the same connection...
    second_draft = {
        "field_overrides": {
            "f1": {
                "id": "f1",
                "direction": "send",
                "target": "customer_po",
                "technical_name": "submit.body.po_number",
                "transform": "fixed",
                "rule": {"const": "DRAFT_IN_PROGRESS"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    svc.save_instance_override_draft("conn-a", "ODOO", json.dumps(second_draft), "carol")

    # ...and real delivery must still see the previously-approved live value, unaffected.
    assert svc.get_live_fields("ODOO", "conn-a")[0].rule == {"const": "LIVE_VALUE"}

    # The editor/preview, by contrast, now shows the new draft (draft-or-live precedence).
    assert svc.get_merged_fields("ODOO", "conn-a")[0].field.rule == {"const": "DRAFT_IN_PROGRESS"}
    assert svc.get_instance_override("conn-a").status == "draft"


def test_discarding_an_in_progress_draft_leaves_the_live_override_exactly_as_it_was() -> None:
    """Acceptance criterion: nothing about "discarding" a draft needs its own API — the
    live row is a separate, untouched version the whole time a draft is being edited, so
    simply never approving the draft (the only "discard" this app models) leaves the live
    override exactly as approved."""
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    live_content = {
        "field_overrides": {
            "f1": {
                "id": "f1",
                "direction": "send",
                "target": "customer_po",
                "technical_name": "submit.body.po_number",
                "transform": "fixed",
                "rule": {"const": "LIVE_VALUE"},
                "missing": None,
                "examples": [],
            }
        },
        "status_rule_overrides": {},
    }
    live_override = svc.save_instance_override_draft(
        "conn-a", "ODOO", json.dumps(live_content), "alice"
    )
    svc.approve_instance_override("conn-a", live_override.version, "bob")
    live_before = svc.get_live_fields("ODOO", "conn-a")

    svc.save_instance_override_draft(
        "conn-a",
        "ODOO",
        json.dumps({"field_overrides": {"f1": None}, "status_rule_overrides": {}}),
        "carol",
    )
    # the draft is simply never approved — "discarding" it
    assert svc.get_live_fields("ODOO", "conn-a") == live_before


def test_removed_field_override_becomes_unset_not_dropped() -> None:
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    override_content = {
        "field_overrides": {"f1": None},
        "status_rule_overrides": {},
    }
    override = svc.save_instance_override_draft(
        "conn-a", "ODOO", json.dumps(override_content), "alice"
    )
    svc.approve_instance_override("conn-a", override.version, "bob")

    rows = svc.get_live_fields("ODOO", "conn-a")
    assert len(rows) == 1
    assert rows[0].id == "f1"
    assert rows[0].rule == {"unset": True}


# ---------- get_live_status_rules / resolve_canonical_status ----------


def test_resolve_canonical_status_uses_the_live_document_when_present() -> None:
    svc = _service()
    _approve(svc, "ODOO", _STATUS_CONTENT)
    confirmed = svc.resolve_canonical_status("ODOO", None, {"status": "open"})
    closed = svc.resolve_canonical_status("ODOO", None, {"status": "done"})
    assert confirmed == CanonicalStatus.CONFIRMED
    assert closed == CanonicalStatus.CLOSED
    assert svc.resolve_canonical_status("ODOO", None, {"status": "huh"}) is None


def test_resolve_canonical_status_falls_back_with_no_live_rules() -> None:
    svc = _service()
    # no document at all for ODOO
    assert (
        svc.resolve_canonical_status("ODOO", None, {"state": "sale"}) == CanonicalStatus.CONFIRMED
    )


def test_a_fields_only_document_still_falls_back_to_status_mappers() -> None:
    """Approving a Field Mapping document with no status rules of its own must not turn off
    status transitions for that erp_type — STATUS_MAPPERS stays the fallback, not a seed."""
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)  # status_rules: []
    assert (
        svc.resolve_canonical_status("ODOO", None, {"state": "sale"}) == CanonicalStatus.CONFIRMED
    )


def test_resolve_canonical_status_pending_draft_rules_are_ignored() -> None:
    svc = _service()
    _approve(svc, "ODOO", _STATUS_CONTENT)
    svc.save_draft(
        "ODOO",
        json.dumps({**_STATUS_CONTENT, "status_rules": []}),
        base_version=1,
        author="alice",
    )
    confirmed = svc.resolve_canonical_status("ODOO", None, {"status": "open"})
    assert confirmed == CanonicalStatus.CONFIRMED


# ---------- get_live_error_rules (BE-27) ----------

_ERROR_CONTENT = {
    "fields": [],
    "status_rules": [],
    "error_rules": [
        {
            "id": "e1",
            "match": {"statuses": [418]},
            "action": "retry_backoff",
            "reseller_message": None,
            "silent_note": None,
            "built_in": False,
        }
    ],
    "retry": {},
}


def test_get_live_error_rules_reads_the_approved_type_level_document() -> None:
    svc = _service()
    _approve(svc, "ODOO", _ERROR_CONTENT)
    rows = svc.get_live_error_rules("ODOO")
    assert [r.id for r in rows] == ["e1"]


def test_get_live_error_rules_ignores_a_pending_draft() -> None:
    svc = _service()
    _approve(svc, "ODOO", _ERROR_CONTENT)
    svc.save_draft(
        "ODOO",
        json.dumps({**_ERROR_CONTENT, "error_rules": []}),
        base_version=1,
        author="alice",
    )
    rows = svc.get_live_error_rules("ODOO")
    assert [r.id for r in rows] == ["e1"]


def test_get_live_error_rules_with_no_document_is_empty() -> None:
    svc = _service()
    assert svc.get_live_error_rules("SAP") == []


_RETRY_CONTENT = {
    "fields": [],
    "status_rules": [],
    "error_rules": [],
    "retry": {"schedule_minutes": [10, 30], "then_every_minutes": 60, "give_up_after_hours": 4},
}


def test_get_live_retry_policy_reads_the_approved_type_level_schedule() -> None:
    svc = _service()
    _approve(svc, "ODOO", _RETRY_CONTENT)
    policy = svc.get_live_retry_policy("ODOO")
    assert policy is not None
    assert policy.schedule_minutes == [10, 30]


def test_get_live_retry_policy_ignores_a_pending_draft() -> None:
    svc = _service()
    _approve(svc, "ODOO", _RETRY_CONTENT)
    svc.save_draft(
        "ODOO",
        json.dumps({**_RETRY_CONTENT, "retry": {}}),
        base_version=1,
        author="alice",
    )
    policy = svc.get_live_retry_policy("ODOO")
    assert policy is not None
    assert policy.schedule_minutes == [10, 30]


def test_get_live_retry_policy_is_none_with_no_document() -> None:
    svc = _service()
    assert svc.get_live_retry_policy("SAP") is None


def test_get_live_retry_policy_is_none_when_the_schedule_was_never_filled_in() -> None:
    """A document approved only for Field Mapping (say) still carries a default, empty
    `RetryPolicySpec` — nothing to compute a delay from, same as having no document."""
    svc = _service()
    _approve(svc, "ODOO", _FIELDS_CONTENT)
    assert svc.get_live_retry_policy("ODOO") is None
