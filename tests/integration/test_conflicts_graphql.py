"""Operator GraphQL wiring for BE-06's conflict grouping, bulk resolve/retry,
connection incidents, and approval-gated resolution (memory profile).

Lives under tests/ (not under src/) for the same reason as test_mapping_graphql.py:
imports the api host layer, which the import-linter layered contract forbids module
code from doing.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.modules.integration.conflicts.application.service import ConflictService
from src.modules.integration.conflicts.domain.models import Resolution
from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.sales.ordering.domain.models import OrderLine
from src.shared.config import Settings, get_settings
from src.shared.erp_probe.stub import StubErpProbe
from src.shared.types import TenantId

_SCHEMA = build_operator_schema()


def _settings() -> Settings:
    return replace(
        get_settings(),
        profile="memory",
        erp_adapter_mode="stub",
        worker_roles=frozenset(),
        mapping_llm_provider=None,
    )


def _context(container, username: str = "alice") -> GraphQLContext:
    return GraphQLContext(
        container=container, tenant_id="tnt_demo", roles=("ORDER_OPS", "ADMIN"), username=username
    )


def _submit_order(container, *, subsidiary_id: str, erp_instance_id: str) -> str:
    line = OrderLine(product_key="ANVIL", quantity=Decimal(1), unit_of_measure="EA", line_id="l1")
    order_id = container.order_service.submit_order(
        tenant_id=TenantId("tnt_demo"),
        client_reference="PO-1",
        lines=[line],
        quote_id="",
        subsidiary_id=subsidiary_id,
        end_customer_name="Acme",
        ship_to="1 Main St",
        routed_to_erp_instance_id=erp_instance_id,
    )
    container.drain()
    return str(order_id)


def _fail_delivery(
    container, order_id: str, *, reason_code: str, reason: str, terminal: bool = True
):
    """Records the conflict the way `DeliveryHandler` does. `_submit_order` above
    already leaves every seeded order REJECTED on its own (no binding exists for
    `tnt_demo`/the fake connection ids used here), which is exactly the state
    `retry_delivery` needs - so this never has to force the order's own state."""
    return container.conflicts.record_failure(
        tenant_id="tnt_demo",
        order_id=order_id,
        reason_code=reason_code,
        reason=reason,
        terminal=terminal,
    )


def test_conflict_groups_aggregates_by_cause_subsidiary_and_connection() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_1 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    order_2 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    other_subsidiary = _submit_order(container, subsidiary_id="sub_2", erp_instance_id="conn_1")
    _fail_delivery(container, order_1, reason_code="erp_rejected", reason="customer on hold")
    _fail_delivery(container, order_2, reason_code="erp_rejected", reason="customer on hold")
    _fail_delivery(
        container, other_subsidiary, reason_code="erp_rejected", reason="customer on hold"
    )

    result = _SCHEMA.execute_sync(
        """
        { conflictGroups {
            groupId category reason subsidiaryId erpInstanceId orderCount conflictIds
            severity owner waitingForApproval
        } }
        """,
        context_value=ctx,
    )
    assert not result.errors, result.errors
    groups = result.data["conflictGroups"]
    assert len(groups) == 2
    sub_1_group = next(g for g in groups if g["subsidiaryId"] == "sub_1")
    assert sub_1_group["category"] == "CUSTOMER_ON_HOLD"
    assert sub_1_group["orderCount"] == 2
    assert sub_1_group["erpInstanceId"] == "conn_1"
    assert sub_1_group["owner"] is None
    assert sub_1_group["waitingForApproval"] is False
    assert len(sub_1_group["conflictIds"]) == 2


def test_open_conflict_count_matches_the_real_number_of_open_conflicts() -> None:
    """BE-35: the nav badge's count, wired to the same "open" definition as
    `conflictGroups` itself — never a hardcoded fixture number."""
    container = build_container(_settings())
    ctx = _context(container)
    order_1 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    order_2 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    _fail_delivery(container, order_1, reason_code="erp_rejected", reason="customer on hold")
    _fail_delivery(container, order_2, reason_code="erp_rejected", reason="customer on hold")

    result = _SCHEMA.execute_sync("{ openConflictCount }", context_value=ctx)

    assert not result.errors, result.errors
    assert result.data["openConflictCount"] == 2


def test_open_conflict_count_is_zero_for_a_role_that_cannot_see_conflicts() -> None:
    container = build_container(_settings())
    ctx = GraphQLContext(container=container, tenant_id="tnt_demo", roles=(), username="guest")

    result = _SCHEMA.execute_sync("{ openConflictCount }", context_value=ctx)

    assert not result.errors, result.errors
    assert result.data["openConflictCount"] == 0


def test_unrelated_causes_do_not_merge_into_one_group() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_1 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    order_2 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    _fail_delivery(container, order_1, reason_code="erp_rejected", reason="customer on hold")
    _fail_delivery(
        container, order_2, reason_code="erp_rejected", reason="Ship-to address is incomplete"
    )

    result = _SCHEMA.execute_sync("{ conflictGroups { category orderCount } }", context_value=ctx)
    assert not result.errors, result.errors
    assert len(result.data["conflictGroups"]) == 2


def test_bulk_resolve_conflicts_reports_one_outcome_per_id() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_1 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    order_2 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    cnf_1 = _fail_delivery(container, order_1, reason_code="erp_rejected", reason="on hold")
    cnf_2 = _fail_delivery(container, order_2, reason_code="erp_rejected", reason="on hold")

    result = _SCHEMA.execute_sync(
        """
        mutation($ids: [String!]!, $r: String!) {
          bulkResolveConflicts(conflictIds: $ids, resolution: $r, note: "fixed") {
            conflictId status error
          }
        }
        """,
        variable_values={
            "ids": [cnf_1.conflict_id, cnf_2.conflict_id, "cnf_missing"],
            "r": "ACCEPT_ERP",
        },
        context_value=ctx,
    )
    assert not result.errors, result.errors
    outcomes = {o["conflictId"]: o["status"] for o in result.data["bulkResolveConflicts"]}
    assert outcomes[cnf_1.conflict_id] == "RESOLVED"
    assert outcomes[cnf_2.conflict_id] == "RESOLVED"
    assert outcomes["cnf_missing"] == "NOT_FOUND"

    # Resolved conflicts no longer show up as an open group.
    after = _SCHEMA.execute_sync("{ conflictGroups { orderCount } }", context_value=ctx)
    assert after.data["conflictGroups"] == []


def test_bulk_retry_conflicts_queues_delivery_and_dedupes_one_order() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_id = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    delivery_conflict = _fail_delivery(
        container,
        order_id,
        reason_code="erp_unavailable",
        reason="timed out",
        terminal=False,
    )
    # A second, independent conflict on the SAME order (e.g. an inbound reconcile
    # divergence) - retrying must not re-drive the order twice.
    reconcile_conflict = container.conflicts.record_failure(
        tenant_id="tnt_demo",
        order_id=order_id,
        reason_code="illegal_status_transition",
        reason="timed out",
        terminal=True,
        source="RECONCILE",
    )

    result = _SCHEMA.execute_sync(
        """
        mutation($ids: [String!]!) {
          bulkRetryConflicts(conflictIds: $ids) { conflictId status error }
        }
        """,
        variable_values={"ids": [delivery_conflict.conflict_id, reconcile_conflict.conflict_id]},
        context_value=ctx,
    )
    assert not result.errors, result.errors
    outcomes = {o["conflictId"]: o["status"] for o in result.data["bulkRetryConflicts"]}
    assert outcomes[delivery_conflict.conflict_id] == "QUEUED"
    # shares the first retry's outcome
    assert outcomes[reconcile_conflict.conflict_id] == "QUEUED"


def test_accepting_reseller_on_a_price_mismatch_requires_approval_then_resolves() -> None:
    container = build_container(_settings())
    ctx = _context(container, username="alice")
    order_id = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    conflict = _fail_delivery(
        container,
        order_id,
        reason_code="erp_rejected",
        reason="Unit price differs from the price list",
    )

    resolve = _SCHEMA.execute_sync(
        """
        mutation($id: String!) {
          resolveConflict(conflictId: $id, resolution: "ACCEPT_RESELLER", note: "honour quote") {
            status resolution
          }
        }
        """,
        variable_values={"id": conflict.conflict_id},
        context_value=ctx,
    )
    assert not resolve.errors, resolve.errors
    # Not applied immediately - still open, waiting on an Admin.
    assert resolve.data["resolveConflict"]["status"] == "OPEN"
    assert resolve.data["resolveConflict"]["resolution"] is None

    groups = _SCHEMA.execute_sync("{ conflictGroups { waitingForApproval } }", context_value=ctx)
    assert groups.data["conflictGroups"][0]["waitingForApproval"] is True

    pending = _SCHEMA.execute_sync(
        '{ pendingApprovals(kind: "conflict_resolution") { approvalId status payload } }',
        context_value=ctx,
    )
    [request] = pending.data["pendingApprovals"]
    assert request["status"] == "PENDING"

    # alice can't approve her own request.
    self_approve = _SCHEMA.execute_sync(
        f'mutation {{ approveRequest(approvalId: "{request["approvalId"]}") {{ status }} }}',
        context_value=ctx,
    )
    assert self_approve.errors

    approve = _SCHEMA.execute_sync(
        f'mutation {{ approveRequest(approvalId: "{request["approvalId"]}") {{ status }} }}',
        context_value=_context(container, username="carol"),
    )
    assert not approve.errors, approve.errors
    assert approve.data["approveRequest"]["status"] == "APPROVED"

    after = _SCHEMA.execute_sync(
        "query($id: String!) { orderConflict(conflictId: $id) { status resolution } }",
        variable_values={"id": conflict.conflict_id},
        context_value=ctx,
    )
    assert after.data["orderConflict"]["status"] == "RESOLVED"
    assert after.data["orderConflict"]["resolution"] == "ACCEPT_RESELLER"


def test_cannot_resolve_or_retry_a_conflict_already_waiting_for_approval() -> None:
    container = build_container(_settings())
    ctx = _context(container, username="alice")
    order_id = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    conflict = _fail_delivery(
        container,
        order_id,
        reason_code="erp_rejected",
        reason="Unit price differs from the price list",
    )
    first = _SCHEMA.execute_sync(
        """
        mutation($id: String!) {
          resolveConflict(conflictId: $id, resolution: "ACCEPT_RESELLER", note: "n") { status }
        }
        """,
        variable_values={"id": conflict.conflict_id},
        context_value=ctx,
    )
    assert not first.errors, first.errors

    again = _SCHEMA.execute_sync(
        """
        mutation($id: String!) {
          resolveConflict(conflictId: $id, resolution: "ACCEPT_ERP", note: "n") { status }
        }
        """,
        variable_values={"id": conflict.conflict_id},
        context_value=ctx,
    )
    assert again.errors
    assert "waiting" in again.errors[0].message

    retry = _SCHEMA.execute_sync(
        "mutation($ids: [String!]!) { bulkRetryConflicts(conflictIds: $ids) { status } }",
        variable_values={"ids": [conflict.conflict_id]},
        context_value=ctx,
    )
    assert not retry.errors, retry.errors
    assert retry.data["bulkRetryConflicts"][0]["status"] == "WAITING_FOR_APPROVAL"


def test_connection_incidents_counts_orders_blocked_behind_an_unhealthy_connection() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_service = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, StubErpProbe()
    )
    instance = erp_service.register(
        erp_type="ODOO",
        label="Demo Odoo",
        base_url="https://odoo.example.invalid",
        credentials={},
        secret="s3cret",
    )
    erp_service.record_check(instance.erp_instance_id, "sign_in", "failed", note="bad password")

    order_id = _submit_order(
        container, subsidiary_id="sub_1", erp_instance_id=str(instance.erp_instance_id)
    )
    _fail_delivery(
        container, order_id, reason_code="erp_unavailable", reason="timed out", terminal=False
    )

    result = _SCHEMA.execute_sync(
        "{ connectionIncidents { erpInstanceId health waitingOrders } }", context_value=ctx
    )
    assert not result.errors, result.errors
    [incident] = result.data["connectionIncidents"]
    assert incident["erpInstanceId"] == str(instance.erp_instance_id)
    assert incident["health"] == "cant_sign_in"
    assert incident["waitingOrders"] == 1


def test_resolved_conflict_groups_shows_a_resolution_history_conflict_groups_cannot() -> None:
    """BE-22: once every conflict in a group is resolved, `conflictGroups` (open-only,
    BE-06) stops showing it at all - the history view needs its own query over the same
    grouping logic, applied to closed conflicts instead."""
    container = build_container(_settings())
    ctx = _context(container)
    order_1 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    order_2 = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    cnf_1 = _fail_delivery(container, order_1, reason_code="erp_rejected", reason="on hold")
    cnf_2 = _fail_delivery(container, order_2, reason_code="erp_rejected", reason="on hold")
    container.conflicts.resolve(
        cnf_1.conflict_id, resolution=Resolution.ACCEPT_ERP, note="confirmed", performed_by="alice"
    )
    container.conflicts.resolve(
        cnf_2.conflict_id, resolution=Resolution.DISMISS, note="duplicate", performed_by="alice"
    )

    open_groups = _SCHEMA.execute_sync("{ conflictGroups { orderCount } }", context_value=ctx)
    assert not open_groups.errors, open_groups.errors
    assert open_groups.data["conflictGroups"] == []

    resolved = _SCHEMA.execute_sync(
        """
        { resolvedConflictGroups {
            groupId category subsidiaryId erpInstanceId orderCount conflictIds
            waitingForApproval
        } }
        """,
        context_value=ctx,
    )
    assert not resolved.errors, resolved.errors
    [group] = resolved.data["resolvedConflictGroups"]
    assert group["orderCount"] == 2
    assert group["waitingForApproval"] is False
    assert {cnf_1.conflict_id, cnf_2.conflict_id} == set(group["conflictIds"])


def test_resolved_conflict_groups_excludes_conflicts_still_open() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_id = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    _fail_delivery(container, order_id, reason_code="erp_rejected", reason="on hold")

    result = _SCHEMA.execute_sync("{ resolvedConflictGroups { orderCount } }", context_value=ctx)
    assert not result.errors, result.errors
    assert result.data["resolvedConflictGroups"] == []


def test_resolved_conflict_groups_respects_the_since_days_window() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    order_id = _submit_order(container, subsidiary_id="sub_1", erp_instance_id="conn_1")
    conflict = _fail_delivery(container, order_id, reason_code="erp_rejected", reason="on hold")

    long_ago = datetime.now(UTC) - timedelta(days=90)
    # Shares the same underlying repository as `container.conflicts` - a second service
    # instance is the simplest way to resolve a conflict with a clock under test control,
    # without reaching into the repository's own storage directly.
    backdated = ConflictService(container.conflicts._repo, clock=lambda: long_ago)
    backdated.resolve(
        conflict.conflict_id, resolution=Resolution.ACCEPT_ERP, note="old", performed_by="alice"
    )

    default_window = _SCHEMA.execute_sync(
        "{ resolvedConflictGroups { orderCount } }", context_value=ctx
    )
    assert not default_window.errors, default_window.errors
    assert default_window.data["resolvedConflictGroups"] == []

    wide_window = _SCHEMA.execute_sync(
        "{ resolvedConflictGroups(sinceDays: 365) { orderCount } }", context_value=ctx
    )
    assert not wide_window.errors, wide_window.errors
    assert len(wide_window.data["resolvedConflictGroups"]) == 1


def test_connection_incidents_excludes_a_healthy_connection() -> None:
    container = build_container(_settings())
    ctx = _context(container)
    erp_service = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, StubErpProbe()
    )
    erp_service.register(
        erp_type="ODOO",
        label="Demo Odoo",
        base_url="https://odoo.example.invalid",
        credentials={},
        secret="s3cret",
    )
    result = _SCHEMA.execute_sync("{ connectionIncidents { erpInstanceId } }", context_value=ctx)
    assert not result.errors, result.errors
    assert result.data["connectionIncidents"] == []
