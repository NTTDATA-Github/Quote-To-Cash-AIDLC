"""DeadLetterService: lists/clusters dead letters, and acts on them (resend/purge),
one or many at a time, writing an audit row for every action actually taken.

Bulk actions take the explicit dead-letter ids the operator saw on screen, never a
cluster id — the dead-letter queue is live Service Bus state that can change between a
page load and a click, so "resend everything currently in cluster X" would silently act
on whatever happens to be in that bucket *now*, not what the operator actually reviewed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from src.shared.types import generate_id

from ..domain.clustering import cluster_by_rule
from ..domain.models import (
    ActionStatus,
    DeadLetterAction,
    DeadLetterActionOutcome,
    DeadLetterNotFound,
    ResendPurgeRecord,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..domain.models import ClusterVerdict, DeadLetter, DeadLetterCluster
    from .ports import DeadLetterQueue, ResendPurgeHistoryRepository


class DeadLetterService:
    def __init__(
        self,
        queue: DeadLetterQueue,
        history: ResendPurgeHistoryRepository,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._queue = queue
        self._history = history
        self._clock = clock

    def list_dead_letters(self) -> list[DeadLetter]:
        return self._queue.list_dead_letters()

    def clusters(self) -> list[DeadLetterCluster]:
        """Rule-based only today (see domain/clustering.py). An AI triage field is a
        separate, lazily-loaded thing (slice 3) — never blocks this list."""
        return cluster_by_rule(self.list_dead_letters())

    def history(self, limit: int = 100) -> list[ResendPurgeRecord]:
        return self._history.list_recent(limit)

    def resend(
        self,
        dead_letter_ids: list[str],
        *,
        performed_by: str,
        bulk: bool = False,
        verdict_at_time: ClusterVerdict | None = None,
    ) -> list[DeadLetterActionOutcome]:
        return self._act(
            dead_letter_ids,
            action=DeadLetterAction.RESENT,
            do=self._queue.resend,
            performed_by=performed_by,
            bulk=bulk,
            verdict_at_time=verdict_at_time,
        )

    def purge(
        self,
        dead_letter_ids: list[str],
        *,
        performed_by: str,
        bulk: bool = False,
        verdict_at_time: ClusterVerdict | None = None,
    ) -> list[DeadLetterActionOutcome]:
        return self._act(
            dead_letter_ids,
            action=DeadLetterAction.PURGED,
            do=self._queue.purge,
            performed_by=performed_by,
            bulk=bulk,
            verdict_at_time=verdict_at_time,
        )

    def _act(
        self,
        dead_letter_ids: list[str],
        *,
        action: DeadLetterAction,
        do: Callable[[str], None],
        performed_by: str,
        bulk: bool,
        verdict_at_time: ClusterVerdict | None,
    ) -> list[DeadLetterActionOutcome]:
        # Looked up once, up front: by-id details for the audit row, since the queue
        # ports only confirm success/failure, not what was acted on.
        by_id = {dl.id: dl for dl in self.list_dead_letters()}
        outcomes: list[DeadLetterActionOutcome] = []

        for dead_letter_id in dead_letter_ids:
            found = by_id.get(dead_letter_id)
            if found is None:
                outcomes.append(DeadLetterActionOutcome(dead_letter_id, ActionStatus.NOT_FOUND))
                continue
            try:
                do(dead_letter_id)
            except DeadLetterNotFound:
                outcomes.append(DeadLetterActionOutcome(dead_letter_id, ActionStatus.NOT_FOUND))
                continue
            except Exception as e:  # reported per-id in the outcome, never raised to the caller
                outcomes.append(
                    DeadLetterActionOutcome(dead_letter_id, ActionStatus.FAILED, str(e))
                )
                continue

            self._history.add(
                ResendPurgeRecord(
                    record_id=generate_id("dla"),
                    dead_letter_id=dead_letter_id,
                    source=found.source,
                    event_type=found.event_type,
                    action=action,
                    performed_by=performed_by,
                    performed_at=self._clock(),
                    verdict_at_time=verdict_at_time,
                    bulk=bulk,
                )
            )
            status = (
                ActionStatus.RESENT if action is DeadLetterAction.RESENT else ActionStatus.PURGED
            )
            outcomes.append(DeadLetterActionOutcome(dead_letter_id, status))

        return outcomes
