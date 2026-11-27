"""Dead letter: one Service Bus message that exhausted its delivery retries.

Deliberately thin — no payload, no customer/order data. The dead-letter viewer (and any
AI triage over it) needs enough to say *why* something failed and decide whether it's
safe to resend, never the message's actual business content.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True)
class DeadLetter:
    """`id` is a stable composite (source + event_id + enqueued_at), not a Service Bus
    sequence number — sequence numbers are only valid within one receive session, and this
    id has to survive from one page load to the next resend/purge click."""

    id: str
    source: str  # the subscription this was dead-lettered from
    event_id: str
    event_type: str
    stream_id: str  # preserved on resend, so the resent message keeps its session_id
    reason: str | None
    description: str | None
    delivery_count: int
    enqueued_at: datetime
    dead_lettered_at: datetime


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


class DeadLetterNotFound(Exception):
    pass
