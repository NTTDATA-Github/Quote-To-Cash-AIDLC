"""Operator GraphQL wiring for BE-21/BE-26: a connection override draft opens a real
PENDING `connection_override` approval request, through the same generic `ApprovalRequest`
primitive (BE-01) the ERP type draft and subsidiary-move kinds already use — self-approval
refused server-side, a reject path, and no bespoke `approveConnectionOverride` mutation.
Lives under tests/ (not src/), same reason as test_mapping_chat_graphql.py: it imports the
api host layer, which the import-linter layered contract forbids module code from doing.
"""

from __future__ import annotations

from dataclasses import replace

from src.api.graphql.context import GraphQLContext
from src.api.graphql.operator.schema import build_operator_schema
from src.composition import build_container
from src.shared.config import Settings, get_settings

_SCHEMA = build_operator_schema()


def _settings() -> Settings:
    return replace(
        get_settings(), profile="memory", erp_adapter_mode="stub", worker_roles=frozenset()
    )


def _context(container, roles: tuple[str, ...], username: str) -> GraphQLContext:
    return GraphQLContext(container=container, tenant_id="tnt_demo", roles=roles, username=username)


_SAVE_DRAFT = """
mutation($i:String!, $c:String!){
  saveConnectionOverrideDraft(erpInstanceId:$i, erpType:"ODOO", contentText:$c)
}
"""

_EMPTY_OVERRIDE = '{"field_overrides": {}, "status_rule_overrides": {}}'


def _save_draft_and_get_approval_id(container, requester_ctx: GraphQLContext) -> str:
    _SCHEMA.execute_sync(
        _SAVE_DRAFT,
        variable_values={"i": "conn-1", "c": _EMPTY_OVERRIDE},
        context_value=requester_ctx,
    )
    pending = _SCHEMA.execute_sync(
        'query{ pendingApprovals(kind:"connection_override"){ approvalId } }',
        context_value=requester_ctx,
    )
    return pending.data["pendingApprovals"][0]["approvalId"]


def test_save_connection_override_draft_opens_a_pending_approval() -> None:
    container = build_container(_settings())
    ctx = _context(container, ("INTEGRATION",), "alice")
    save = _SCHEMA.execute_sync(
        _SAVE_DRAFT, variable_values={"i": "conn-1", "c": _EMPTY_OVERRIDE}, context_value=ctx
    )
    assert save.errors is None, save.errors
    assert save.data["saveConnectionOverrideDraft"] is True

    pending = _SCHEMA.execute_sync(
        'query{ pendingApprovals(kind:"connection_override"){ subjectId status requestedBy } }',
        context_value=ctx,
    )
    assert pending.errors is None, pending.errors
    rows = pending.data["pendingApprovals"]
    assert len(rows) == 1
    assert rows[0] == {"subjectId": "conn-1", "status": "PENDING", "requestedBy": "alice"}


def test_approve_connection_override_refuses_self_approval() -> None:
    container = build_container(_settings())
    requester_ctx = _context(container, ("INTEGRATION",), "alice")
    approval_id = _save_draft_and_get_approval_id(container, requester_ctx)

    # Alice requested this draft's approval — even as an admin, she can't decide her own.
    self_approve_ctx = _context(container, ("ADMIN",), "alice")
    result = _SCHEMA.execute_sync(
        "mutation($a:String!){ approveRequest(approvalId:$a){ status } }",
        variable_values={"a": approval_id},
        context_value=self_approve_ctx,
    )
    assert result.errors
    assert "cannot decide its own request" in result.errors[0].message


def test_approve_connection_override_requires_admin_role() -> None:
    container = build_container(_settings())
    requester_ctx = _context(container, ("INTEGRATION",), "alice")
    approval_id = _save_draft_and_get_approval_id(container, requester_ctx)

    non_admin_ctx = _context(container, ("INTEGRATION",), "bob")
    result = _SCHEMA.execute_sync(
        "mutation($a:String!){ approveRequest(approvalId:$a){ status } }",
        variable_values={"a": approval_id},
        context_value=non_admin_ctx,
    )
    assert result.errors
    assert "ADMIN" in result.errors[0].message


def test_a_different_admin_can_approve_and_the_override_goes_live() -> None:
    container = build_container(_settings())
    requester_ctx = _context(container, ("INTEGRATION",), "alice")
    approval_id = _save_draft_and_get_approval_id(container, requester_ctx)

    admin_ctx = _context(container, ("ADMIN",), "bob")
    result = _SCHEMA.execute_sync(
        "mutation($a:String!){ approveRequest(approvalId:$a){ status decidedBy } }",
        variable_values={"a": approval_id},
        context_value=admin_ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["approveRequest"] == {"status": "APPROVED", "decidedBy": "bob"}

    # the applier actually ran: the override is live now, not just the request record
    override = container.type_document_service.get_instance_override("conn-1")
    assert override.status == "live"
    assert override.approved_by == "bob"

    # no longer pending
    pending_after = _SCHEMA.execute_sync(
        'query{ pendingApprovals(kind:"connection_override"){ approvalId } }',
        context_value=requester_ctx,
    )
    assert pending_after.data["pendingApprovals"] == []


def test_reject_connection_override_leaves_it_a_draft() -> None:
    container = build_container(_settings())
    requester_ctx = _context(container, ("INTEGRATION",), "alice")
    approval_id = _save_draft_and_get_approval_id(container, requester_ctx)

    admin_ctx = _context(container, ("ADMIN",), "bob")
    result = _SCHEMA.execute_sync(
        'mutation($a:String!){ rejectRequest(approvalId:$a, note:"not ready"){ status note } }',
        variable_values={"a": approval_id},
        context_value=admin_ctx,
    )
    assert result.errors is None, result.errors
    assert result.data["rejectRequest"] == {"status": "REJECTED", "note": "not ready"}

    override = container.type_document_service.get_instance_override("conn-1")
    assert override.status == "draft"  # rejecting decides the request, not the content
