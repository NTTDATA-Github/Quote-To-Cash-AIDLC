"""In-memory dead-letter queue (memory profile and tests).

Nothing dead-letters on its own in the memory profile — there's no real Service Bus
transport retry to exhaust. `seed_demo` populates realistic bursts (one genuinely
transient-looking burst, one that looks like it needs a human, a couple of one-offs) so
the feature has something real to cluster and act on locally, the same way
`DEMO_REJECT_ERP_CUSTOMERS` seeds conflicts.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from src.shared.types import generate_id

from ..domain.models import DeadLetter, DeadLetterNotFound, HealthPoint, ResendPurgeRecord

if TYPE_CHECKING:
    from collections.abc import Callable


class InMemoryDeadLetterQueue:
    def __init__(self) -> None:
        self._items: dict[str, DeadLetter] = {}

    def seed_demo(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)

        def add(
            source: str,
            event_type: str,
            stream_id: str,
            reason: str,
            description: str,
            delivery_count: int,
            minutes_ago: int,
        ) -> None:
            dead_lettered_at = now - timedelta(minutes=minutes_ago)
            event_id = generate_id("evt")
            self._items[f"{source}_{event_id}_{dead_lettered_at.isoformat()}"] = DeadLetter(
                id=f"{source}_{event_id}_{dead_lettered_at.isoformat()}",
                source=source,
                event_id=event_id,
                event_type=event_type,
                stream_id=stream_id,
                reason=reason,
                description=description,
                delivery_count=delivery_count,
                enqueued_at=dead_lettered_at - timedelta(minutes=1),
                dead_lettered_at=dead_lettered_at,
            )

        # Burst 1: NetSuite was down for ~20 minutes, already recovered - genuinely
        # transient, should cluster as SAFE_TO_RESEND.
        for i, minutes_ago in enumerate([42, 38, 35, 31, 27, 24]):
            add(
                "order-delivery",
                "OrderSentToErp",
                f"ord_netsuite_{i}",
                "Request timed out",
                "NetSuite API did not respond within 30s",
                3,
                minutes_ago,
            )

        # Burst 2: a schema mismatch that's still happening right now - needs a human,
        # resending as-is will just fail the same way again.
        for i, minutes_ago in enumerate([15, 11, 8, 4, 1]):
            add(
                "order-processing",
                "OrderConfirmed",
                f"ord_schema_{i}",
                "KeyError: 'shipToAddress'",
                "Handler crashed: payload is missing a field the current code expects",
                5,
                minutes_ago,
            )

        # Two unrelated one-offs - each its own cluster of one.
        add(
            "projections",
            "InvoiceIssued",
            "ord_oneoff_1",
            "erp_instance reset by peer",
            "Transient network blip while updating the projection store",
            4,
            55,
        )
        add(
            "webhook-dispatch",
            "OrderStatusChanged",
            "ord_oneoff_2",
            "ValueError: unknown reseller webhook auth_type",
            "A reseller's webhook config references an auth_type this version doesn't know",
            5,
            70,
        )

    def list_dead_letters(self) -> list[DeadLetter]:
        return list(self._items.values())

    def resend(self, dead_letter_id: str) -> None:
        self._remove(dead_letter_id)

    def purge(self, dead_letter_id: str) -> None:
        self._remove(dead_letter_id)

    def _remove(self, dead_letter_id: str) -> None:
        if dead_letter_id not in self._items:
            raise DeadLetterNotFound(dead_letter_id)
        del self._items[dead_letter_id]


class StubDeadLetterQueue:
    """Placeholder for the postgres profile until the real Azure Service Bus adapter
    exists (slice 4) - always empty, never a working integration. Not used by the memory
    profile, which gets the real (in-process) `InMemoryDeadLetterQueue` above."""

    def list_dead_letters(self) -> list[DeadLetter]:
        return []

    def resend(self, dead_letter_id: str) -> None:
        raise DeadLetterNotFound(dead_letter_id)

    def purge(self, dead_letter_id: str) -> None:
        raise DeadLetterNotFound(dead_letter_id)


_HEALTH_WINDOW = timedelta(hours=4)
_HEALTH_BUCKET = timedelta(minutes=10)


class InMemoryIntegrationHealth:
    """Local-only: the memory profile has no real Service Bus transport, so there's no
    real API telemetry either. Derives a deterministic, believable error-rate series
    from the dead-letter queue's own seeded bursts, purely so the correlation view has
    something real to show locally - never used once an Azure Monitor workspace is
    configured (see composition._integration_health)."""

    def __init__(
        self,
        queue: InMemoryDeadLetterQueue,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._queue = queue
        self._clock = clock

    def recent_error_rate(self) -> list[HealthPoint]:
        now = self._clock()
        start = now - _HEALTH_WINDOW
        n_buckets = int(_HEALTH_WINDOW / _HEALTH_BUCKET)
        # Deterministic low baseline noise (not real randomness, so the page doesn't
        # jitter on every reload) plus a bump wherever a dead letter actually landed -
        # each one implies the upstream call that produced it also errored.
        error_counts = [1 if i % 4 == 0 else 0 for i in range(n_buckets + 1)]
        for dl in self._queue.list_dead_letters():
            offset = dl.dead_lettered_at - start
            if offset < timedelta(0):
                continue
            bucket = int(offset / _HEALTH_BUCKET)
            if 0 <= bucket <= n_buckets:
                error_counts[bucket] += 2
        return [
            HealthPoint(
                timestamp=start + i * _HEALTH_BUCKET,
                error_count=err,
                # Deterministic baseline traffic volume (not real randomness) the errors
                # sit within, so the demo shows a rate, not a count with nothing to
                # divide by - total always covers at least the errors it contains.
                total_count=25 + (i % 5) * 4 + err,
            )
            for i, err in enumerate(error_counts)
        ]

    def source_name(self) -> str:
        return "Local demo signal (not live Azure Monitor)"


class UnavailableIntegrationHealth:
    """No workspace configured and no demo queue to derive from (e.g. the postgres
    profile without Azure Monitor set up) - an empty signal, not an error."""

    def recent_error_rate(self) -> list[HealthPoint]:
        return []

    def source_name(self) -> str:
        return "No signal available"


class InMemoryResendPurgeHistory:
    def __init__(self) -> None:
        self._records: list[ResendPurgeRecord] = []

    def add(self, record: ResendPurgeRecord) -> None:
        self._records.append(record)

    def list_recent(self, limit: int = 100) -> list[ResendPurgeRecord]:
        return sorted(self._records, key=lambda r: r.performed_at, reverse=True)[:limit]
