"""Approval domain errors."""

from __future__ import annotations


class ApprovalNotFound(Exception):
    def __init__(self, approval_id: str) -> None:
        super().__init__(f"approval request '{approval_id}' not found")
        self.approval_id = approval_id


class ApprovalNotPending(Exception):
    """Already decided — approve/reject refuses to decide the same request twice."""

    def __init__(self, approval_id: str, status: str) -> None:
        super().__init__(f"approval request '{approval_id}' is already {status}, not PENDING")
        self.approval_id = approval_id
        self.status = status


class SelfApprovalNotAllowed(Exception):
    """A requester cannot approve or reject their own request (BE-01 decision:
    standard separation-of-duties for an approval gate)."""

    def __init__(self, approval_id: str) -> None:
        super().__init__(
            f"'{approval_id}' was requested by this same user — it cannot decide its own request"
        )
        self.approval_id = approval_id
