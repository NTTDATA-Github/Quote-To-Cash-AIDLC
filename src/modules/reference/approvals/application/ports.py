"""Ports for the approvals module."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..domain.models import ApprovalRequest, ApprovalStatus


class ApprovalRepository(Protocol):
    def save(self, request: ApprovalRequest) -> None:
        """Upsert by `approval_id` — used both for the initial PENDING insert and for
        every later status flip."""
        ...

    def get(self, approval_id: str) -> ApprovalRequest | None: ...
    def get_pending(self, kind: str, subject_id: str) -> ApprovalRequest | None: ...
    def list(
        self, kind: str | None = None, status: ApprovalStatus | None = None
    ) -> list[ApprovalRequest]: ...
