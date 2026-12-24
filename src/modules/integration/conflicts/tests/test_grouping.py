from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.modules.integration.conflicts.domain.grouping import group_open_conflicts
from src.modules.integration.conflicts.domain.models import ConflictStatus, OrderConflict, Severity

NOW = datetime(2026, 10, 26, 9, 0, tzinfo=UTC)


def _conflict(
    conflict_id: str,
    order_id: str,
    *,
    reason_code: str = "erp_rejected",
    reason: str = "customer on hold",
    category: str | None = "CUSTOMER_ON_HOLD",
    severity: Severity = Severity.HIGH,
    due_in_hours: int = 8,
    assigned_to: str | None = None,
    conflicting_fields: list[dict[str, str]] | None = None,
) -> OrderConflict:
    return OrderConflict(
        conflict_id=conflict_id,
        tenant_id="tnt_demo",
        order_id=order_id,
        reason_code=reason_code,
        reason=reason,
        severity=severity,
        status=ConflictStatus.OPEN,
        attempts=1,
        resolution=None,
        resolution_note="",
        opened_at=NOW,
        sla_due_at=NOW + timedelta(hours=due_in_hours),
        resolved_at=None,
        category=category,
        assigned_to=assigned_to,
        conflicting_fields=conflicting_fields or [],
    )


def _owner_of_fixed(subsidiary_id: str, erp_instance_id: str):
    return lambda order_id: (subsidiary_id, erp_instance_id)


def test_same_cause_same_subsidiary_and_connection_group_together() -> None:
    conflicts = [
        _conflict("cnf_1", "ord_1"),
        _conflict("cnf_2", "ord_2"),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert len(groups) == 1
    assert groups[0].order_count == 2
    assert set(groups[0].conflict_ids) == {"cnf_1", "cnf_2"}


def test_different_subsidiaries_never_merge_even_with_the_same_cause() -> None:
    conflicts = [_conflict("cnf_1", "ord_1"), _conflict("cnf_2", "ord_2")]

    def owner_of(order_id: str) -> tuple[str, str]:
        return ("sub_1", "conn_1") if order_id == "ord_1" else ("sub_2", "conn_1")

    groups = group_open_conflicts(conflicts, owner_of)
    assert len(groups) == 2


def test_unrelated_value_mismatches_do_not_merge_despite_identical_reason_text() -> None:
    # Both carry the exact same generic "fields differ" text (service.py's
    # note_value_conflict) - only the field names actually distinguish the cause.
    conflicts = [
        _conflict(
            "cnf_1",
            "ord_1",
            reason_code="value_mismatch",
            reason="1 field differs between the platform and the ERP.",
            category="OTHER",
            conflicting_fields=[{"field": "Quantity · GEAR", "platform": "5", "erp": "4"}],
        ),
        _conflict(
            "cnf_2",
            "ord_2",
            reason_code="value_mismatch",
            reason="1 field differs between the platform and the ERP.",
            category="OTHER",
            conflicting_fields=[
                {"field": "Unit price · ANVIL", "platform": "19.99", "erp": "24.99"}
            ],
        ),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert len(groups) == 2


def test_same_value_mismatch_field_does_group_together() -> None:
    conflicts = [
        _conflict(
            "cnf_1",
            "ord_1",
            reason_code="value_mismatch",
            reason="1 field differs between the platform and the ERP.",
            category="OTHER",
            conflicting_fields=[
                {"field": "Unit price · ANVIL", "platform": "19.99", "erp": "24.99"}
            ],
        ),
        _conflict(
            "cnf_2",
            "ord_2",
            reason_code="value_mismatch",
            reason="1 field differs between the platform and the ERP.",
            category="OTHER",
            conflicting_fields=[
                {"field": "Unit price · ANVIL", "platform": "18.00", "erp": "24.99"}
            ],
        ),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert len(groups) == 1
    assert groups[0].order_count == 2


def test_group_severity_is_the_highest_among_members() -> None:
    conflicts = [
        _conflict("cnf_1", "ord_1", severity=Severity.MEDIUM),
        _conflict("cnf_2", "ord_2", severity=Severity.HIGH),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert groups[0].severity is Severity.HIGH


def test_group_due_date_is_the_soonest_among_members() -> None:
    conflicts = [
        _conflict("cnf_1", "ord_1", due_in_hours=48),
        _conflict("cnf_2", "ord_2", due_in_hours=4),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert groups[0].sla_due_at == NOW + timedelta(hours=4)


def test_owner_is_set_only_when_every_member_shares_it() -> None:
    shared = [
        _conflict("cnf_1", "ord_1", assigned_to="alice"),
        _conflict("cnf_2", "ord_2", assigned_to="alice"),
    ]
    assert group_open_conflicts(shared, _owner_of_fixed("sub_1", "conn_1"))[0].owner == "alice"

    mixed = [
        _conflict("cnf_1", "ord_1", assigned_to="alice"),
        _conflict("cnf_2", "ord_2", assigned_to="bob"),
    ]
    assert group_open_conflicts(mixed, _owner_of_fixed("sub_1", "conn_1"))[0].owner is None

    unassigned = [_conflict("cnf_1", "ord_1"), _conflict("cnf_2", "ord_2")]
    assert group_open_conflicts(unassigned, _owner_of_fixed("sub_1", "conn_1"))[0].owner is None


def test_group_id_is_stable_across_separate_calls_with_the_same_key() -> None:
    conflicts = [_conflict("cnf_1", "ord_1")]
    first = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))[0].group_id
    second = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))[0].group_id
    assert first == second


def test_groups_are_sorted_soonest_due_first() -> None:
    conflicts = [
        _conflict("cnf_1", "ord_1", reason="customer on hold", due_in_hours=48),
        _conflict(
            "cnf_2", "ord_2", reason="address rejected", category="ADDRESS_PROBLEM", due_in_hours=2
        ),
    ]
    groups = group_open_conflicts(conflicts, _owner_of_fixed("sub_1", "conn_1"))
    assert [g.conflict_ids[0] for g in groups] == ["cnf_2", "cnf_1"]
