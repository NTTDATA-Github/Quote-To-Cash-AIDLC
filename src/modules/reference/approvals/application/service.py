"""`ApprovalService` — the one place that opens, decides and lists approval requests.

Generic by design (BE-01): it knows nothing about ERP type drafts or subsidiary moves,
only `kind`/`subject_id`/`payload` strings. The side effect a kind's approval actually
triggers (promoting a draft to live, applying a subsidiary's new route, ...) is an
`applier` callback supplied by the caller (wired once, per kind, in `composition.py`) —
this keeps the module a leaf (no dependency on `sales`/`integration`), same reasoning as
`tenancy`/`erp_instances`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.shared.types import generate_id

from ..domain.errors import ApprovalNotFound, ApprovalNotPending, SelfApprovalNotAllowed
from ..domain.models import ApprovalRequest, ApprovalStatus

if TYPE_CHECKING:
    from .ports import ApprovalRepository

Applier = Callable[[ApprovalRequest], None]


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ApprovalService:
    def __init__(
        self, repo: ApprovalRepository, appliers: dict[str, Applier] | None = None
    ) -> None:
        self._repo = repo
        self._appliers = appliers or {}

    def request(
        self, kind: str, subject_id: str, payload: dict[str, str], requested_by: str
    ) -> ApprovalRequest:
        """Opens a fresh PENDING request. A still-PENDING request for the same
        `(kind, subject_id)` is superseded (marked REJECTED with a note) first, so an
        approver is never left approving content a newer request has already replaced —
        e.g. a second hand-edit saved before the first draft's approval was decided."""
        pending = self._repo.get_pending(kind, subject_id)
        if pending is not None:
            self._repo.save(
                replace(
                    pending,
                    status=ApprovalStatus.REJECTED,
                    decided_by=requested_by,
                    decided_at=_now(),
                    note="superseded by a newer request",
                )
            )
        request = ApprovalRequest(
            approval_id=generate_id("apr"),
            kind=kind,
            subject_id=subject_id,
            payload=payload,
            status=ApprovalStatus.PENDING,
            requested_by=requested_by,
            requested_at=_now(),
        )
        self._repo.save(request)
        return request

    def approve(self, approval_id: str, decided_by: str) -> ApprovalRequest:
        """Applies the kind's registered effect, then — only once that succeeds — marks
        the request APPROVED. A raising applier leaves the request PENDING, so a failed
        apply can be retried rather than silently recorded as approved."""
        pending = self._require_pending(approval_id, decided_by)
        decided = replace(
            pending, status=ApprovalStatus.APPROVED, decided_by=decided_by, decided_at=_now()
        )
        applier = self._appliers.get(pending.kind)
        if applier is not None:
            applier(decided)
        self._repo.save(decided)
        return decided

    def reject(self, approval_id: str, decided_by: str, note: str = "") -> ApprovalRequest:
        pending = self._require_pending(approval_id, decided_by)
        decided = replace(
            pending,
            status=ApprovalStatus.REJECTED,
            decided_by=decided_by,
            decided_at=_now(),
            note=note or None,
        )
        self._repo.save(decided)
        return decided

    def _require_pending(self, approval_id: str, decided_by: str) -> ApprovalRequest:
        request = self._repo.get(approval_id)
        if request is None:
            raise ApprovalNotFound(approval_id)
        if request.status is not ApprovalStatus.PENDING:
            raise ApprovalNotPending(approval_id, request.status.value)
        if request.requested_by == decided_by:
            raise SelfApprovalNotAllowed(approval_id)
        return request

    def get(self, approval_id: str) -> ApprovalRequest | None:
        return self._repo.get(approval_id)

    def list(
        self, kind: str | None = None, status: ApprovalStatus | None = None
    ) -> list[ApprovalRequest]:
        return self._repo.list(kind=kind, status=status)

    def pending_count(self, exclude_requested_by: str | None = None) -> int:
        """ "Pending my approval" (BE-01 decision: a queryable count, not email) — excludes
        the caller's own requests since they could never approve those anyway (BE-01's
        self-approval rule)."""
        pending = self._repo.list(status=ApprovalStatus.PENDING)
        if exclude_requested_by is not None:
            pending = [r for r in pending if r.requested_by != exclude_requested_by]
        return len(pending)
