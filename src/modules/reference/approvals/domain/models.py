"""The approval primitive (BE-01): a pending request for an operator action that needs a
second person's sign-off before it takes effect. `kind` names what's being approved
("erp_type_draft", "subsidiary_move", ...); `subject_id` + `payload` carry whatever that
kind's applier needs to actually make the change once approved — this module never reads
either, so a new kind needs no change here, only a new applier wired in composition.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class ApprovalRequest:
    approval_id: str
    kind: str
    subject_id: str
    payload: dict[str, str]
    status: ApprovalStatus
    requested_by: str
    requested_at: str
    decided_by: str | None = None
    decided_at: str | None = None
    note: str | None = None
