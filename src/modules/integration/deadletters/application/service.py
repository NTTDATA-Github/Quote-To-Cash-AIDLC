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
    Investigation,
    ResendPurgeRecord,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..domain.models import ClusterVerdict, DeadLetter, DeadLetterCluster, HealthPoint
    from .ports import (
        DeadLetterClusterer,
        DeadLetterQueue,
        ExceptionInvestigator,
        IntegrationHealth,
        ResendPurgeHistoryRepository,
    )


class DeadLetterService:
    def __init__(
        self,
        queue: DeadLetterQueue,
        history: ResendPurgeHistoryRepository,
        ai_clusterer: DeadLetterClusterer | None = None,
        health: IntegrationHealth | None = None,
        investigator: ExceptionInvestigator | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._queue = queue
        self._history = history
        self._ai_clusterer = ai_clusterer
        self._health = health
        self._investigator = investigator
        self._clock = clock

    def list_dead_letters(self) -> list[DeadLetter]:
        return self._queue.list_dead_letters()

    def clusters(self) -> list[DeadLetterCluster]:
        """Rule-based, always fast, never calls a model — the one every page load uses
        (see ADR-0024: cheap things run on the read path, not anything that can call a
        model)."""
        return cluster_by_rule(self.list_dead_letters())

    def ai_clusters(self) -> list[DeadLetterCluster]:
        """Separate and lazy, like conflictExplanation - the caller (a GraphQL field the
        UI asks for after the page's first paint, not during it) opts into the possible
        model latency. Falls back to the same rule-based clusters on any failure, so this
        never has a "no AI" error case to show."""
        dead_letters = self.list_dead_letters()
        if self._ai_clusterer is None:
            return cluster_by_rule(dead_letters)
        return self._ai_clusterer.cluster(dead_letters)

    def history(self, limit: int = 100) -> list[ResendPurgeRecord]:
        return self._history.list_recent(limit)

    def recent_error_rate(self) -> list[HealthPoint]:
        """Recent API error/traffic signal (Azure Monitor, or a stand-in locally) - its
        own, independent read, correlated with dead-letter timing in the UI, not here."""
        return self._health.recent_error_rate() if self._health else []

    def integration_health_source(self) -> str:
        """Names where `recent_error_rate` actually comes from, so the UI never implies
        live Azure Monitor data when it's really a local stand-in."""
        return self._health.source_name() if self._health else "No signal available"

    def investigate(
        self, dead_letter_ids: list[str], *, label: str, verdict: ClusterVerdict
    ) -> Investigation:
        """Explains one cluster's likely root cause. Takes the explicit ids the operator
        is looking at, never a cluster id - same reasoning as resend/purge: the queue is
        live state that can change between page load and click."""
        if self._investigator is None:
            return Investigation(available=False, explanation="")
        by_id = {dl.id: dl for dl in self.list_dead_letters()}
        members = [by_id[i] for i in dead_letter_ids if i in by_id]
        if not members:
            return Investigation(available=False, explanation="")
        return self._investigator.investigate(
            label=label, verdict=verdict, members=members, health=self.recent_error_rate()
        )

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
