from __future__ import annotations

import pytest

from src.modules.reference.approvals.application.service import ApprovalService
from src.modules.reference.approvals.domain.errors import (
    ApprovalNotFound,
    ApprovalNotPending,
    SelfApprovalNotAllowed,
)
from src.modules.reference.approvals.domain.models import ApprovalRequest, ApprovalStatus
from src.modules.reference.approvals.infrastructure.memory import MemoryApprovalRepository


def _service(appliers: dict | None = None) -> ApprovalService:
    return ApprovalService(MemoryApprovalRepository(), appliers)


def test_request_opens_a_pending_row() -> None:
    svc = _service()
    req = svc.request("widget", "w1", {"k": "v"}, requested_by="alice")
    assert req.status is ApprovalStatus.PENDING
    assert req.requested_by == "alice"
    assert req.decided_by is None
    assert svc.get(req.approval_id) == req


def test_approve_requires_a_different_user_than_the_requester() -> None:
    svc = _service()
    req = svc.request("widget", "w1", {}, requested_by="alice")
    with pytest.raises(SelfApprovalNotAllowed):
        svc.approve(req.approval_id, decided_by="alice")
    # still pending — the self-approval attempt did not decide it
    assert svc.get(req.approval_id).status is ApprovalStatus.PENDING


def test_reject_also_requires_a_different_user() -> None:
    svc = _service()
    req = svc.request("widget", "w1", {}, requested_by="alice")
    with pytest.raises(SelfApprovalNotAllowed):
        svc.reject(req.approval_id, decided_by="alice")


def test_approve_runs_the_kinds_applier_then_marks_approved() -> None:
    applied: list[ApprovalRequest] = []
    svc = _service({"widget": applied.append})
    req = svc.request("widget", "w1", {"color": "red"}, requested_by="alice")
    decided = svc.approve(req.approval_id, decided_by="bob")
    assert decided.status is ApprovalStatus.APPROVED
    assert decided.decided_by == "bob"
    assert len(applied) == 1
    assert applied[0].payload == {"color": "red"}
    assert applied[0].decided_by == "bob"  # the applier sees the full decided context


def test_a_raising_applier_leaves_the_request_pending() -> None:
    def boom(_: ApprovalRequest) -> None:
        raise ValueError("downstream refused it")

    svc = _service({"widget": boom})
    req = svc.request("widget", "w1", {}, requested_by="alice")
    with pytest.raises(ValueError, match="downstream refused it"):
        svc.approve(req.approval_id, decided_by="bob")
    assert svc.get(req.approval_id).status is ApprovalStatus.PENDING


def test_a_decided_request_cannot_be_decided_again() -> None:
    svc = _service()
    req = svc.request("widget", "w1", {}, requested_by="alice")
    svc.approve(req.approval_id, decided_by="bob")
    with pytest.raises(ApprovalNotPending):
        svc.approve(req.approval_id, decided_by="carol")
    with pytest.raises(ApprovalNotPending):
        svc.reject(req.approval_id, decided_by="carol")


def test_unknown_approval_id_raises_not_found() -> None:
    svc = _service()
    with pytest.raises(ApprovalNotFound):
        svc.approve("apr_missing", decided_by="bob")


def test_a_new_request_for_the_same_subject_supersedes_the_old_pending_one() -> None:
    svc = _service()
    first = svc.request("widget", "w1", {"v": "1"}, requested_by="alice")
    second = svc.request("widget", "w1", {"v": "2"}, requested_by="alice")
    assert svc.get(first.approval_id).status is ApprovalStatus.REJECTED
    assert svc.get(first.approval_id).note == "superseded by a newer request"
    assert svc.get(second.approval_id).status is ApprovalStatus.PENDING
    # the stale request can no longer be approved by someone who never saw v2
    with pytest.raises(ApprovalNotPending):
        svc.approve(first.approval_id, decided_by="bob")


def test_pending_count_excludes_the_callers_own_requests() -> None:
    svc = _service()
    svc.request("widget", "w1", {}, requested_by="alice")
    svc.request("widget", "w2", {}, requested_by="bob")
    assert svc.pending_count() == 2
    assert svc.pending_count(exclude_requested_by="alice") == 1
    assert svc.pending_count(exclude_requested_by="carol") == 2


def test_list_filters_by_kind_and_status() -> None:
    svc = _service()
    a = svc.request("widget", "w1", {}, requested_by="alice")
    svc.request("gadget", "g1", {}, requested_by="alice")
    svc.approve(a.approval_id, decided_by="bob")
    assert {r.subject_id for r in svc.list(kind="widget")} == {"w1"}
    assert {r.subject_id for r in svc.list(status=ApprovalStatus.APPROVED)} == {"w1"}
    assert {r.subject_id for r in svc.list(status=ApprovalStatus.PENDING)} == {"g1"}
