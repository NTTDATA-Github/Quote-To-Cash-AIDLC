"""Dead letter: one Service Bus message that exhausted its delivery retries.

Deliberately thin — no payload, no customer/order data. The dead-letter viewer (and any
AI triage over it) needs enough to say *why* something failed and decide whether it's
safe to resend, never the message's actual business content.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from src.shared.messaging import DeadLetter, DeadLetterNotFound
from src.shared.monitoring import HealthPoint

if TYPE_CHECKING:
    from datetime import datetime

__all__ = [
    "ActionStatus",
    "ClusterVerdict",
    "DeadLetter",
    "DeadLetterAction",
    "DeadLetterActionOutcome",
    "DeadLetterCluster",
    "DeadLetterNotFound",
    "HealthPoint",
    "Investigation",
    "ResendPurgeRecord",
]


class ClusterVerdict(str, Enum):
    """What a cluster of dead letters looks safe to do next. PURGE is deliberately never
    produced by the rule-based clusterer (see domain/clustering.py) — only a future AI
    triage may *suggest* it, and even then an operator still has to click purge themselves."""

    SAFE_TO_RESEND = "SAFE_TO_RESEND"
    NEEDS_HUMAN = "NEEDS_HUMAN"
    PURGE = "PURGE"


@dataclass(frozen=True)
class DeadLetterCluster:
    cluster_id: str
    label: str
    verdict: ClusterVerdict
    member_ids: tuple[str, ...]
    verdict_source: str  # "RULE" today; "AI" once slice 3 adds triage


@dataclass(frozen=True)
class Investigation:
    """A free-text root-cause explanation for one cluster, built from its own evidence
    plus recent integration health. Free text, not structured fields - unlike clustering,
    nothing downstream parses this; it's read by an operator, never acted on by code."""

    available: bool
    explanation: str


class DeadLetterAction(str, Enum):
    RESENT = "RESENT"
    PURGED = "PURGED"


@dataclass(frozen=True)
class ResendPurgeRecord:
    """One row of the audit trail — the thing Service Bus itself doesn't keep once a
    dead letter is resent or purged. `verdict_at_time` is None for an action taken on one
    message directly (Tab 2), not via a cluster's bulk action (Tab 1)."""

    record_id: str
    dead_letter_id: str
    source: str
    event_type: str
    action: DeadLetterAction
    performed_by: str
    performed_at: datetime
    verdict_at_time: ClusterVerdict | None
    bulk: bool


class ActionStatus(str, Enum):
    RESENT = "RESENT"
    PURGED = "PURGED"
    NOT_FOUND = "NOT_FOUND"
    FAILED = "FAILED"


@dataclass(frozen=True)
class DeadLetterActionOutcome:
    """Result of acting on one dead letter id. Bulk actions return one of these per id —
    the dead-letter queue can change between page load and click, so "not found" is a
    normal outcome, not an error."""

    dead_letter_id: str
    status: ActionStatus
    error: str | None = None
