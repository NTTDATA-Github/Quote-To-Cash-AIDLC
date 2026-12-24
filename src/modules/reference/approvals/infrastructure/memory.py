"""In-memory approval repository — the memory composition profile, and unit tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..domain.models import ApprovalStatus

if TYPE_CHECKING:
    from ..domain.models import ApprovalRequest


class MemoryApprovalRepository:
    def __init__(self) -> None:
        self._rows: dict[str, ApprovalRequest] = {}

    def save(self, request: ApprovalRequest) -> None:
        self._rows[request.approval_id] = request

    def get(self, approval_id: str) -> ApprovalRequest | None:
        return self._rows.get(approval_id)

    def get_pending(self, kind: str, subject_id: str) -> ApprovalRequest | None:
        return next(
            (
                r
                for r in self._rows.values()
                if r.kind == kind
                and r.subject_id == subject_id
                and r.status is ApprovalStatus.PENDING
            ),
            None,
        )

    def list(
        self, kind: str | None = None, status: ApprovalStatus | None = None
    ) -> list[ApprovalRequest]:
        rows = list(self._rows.values())
        if kind is not None:
            rows = [r for r in rows if r.kind == kind]
        if status is not None:
            rows = [r for r in rows if r.status is status]
        return sorted(rows, key=lambda r: r.requested_at)
