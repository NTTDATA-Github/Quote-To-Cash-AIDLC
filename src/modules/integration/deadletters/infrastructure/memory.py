"""In-memory dead-letter queue (memory profile and tests).

Nothing dead-letters on its own in the memory profile — there's no real Service Bus
transport retry to exhaust. `seed_demo` populates realistic bursts (one genuinely
transient-looking burst, one that looks like it needs a human, a couple of one-offs) so
the feature has something real to cluster and act on locally, the same way
`DEMO_REJECT_ERP_CUSTOMERS` seeds conflicts.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.shared.types import generate_id

from ..domain.models import DeadLetter, DeadLetterNotFound, ResendPurgeRecord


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
            "connection reset by peer",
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


class InMemoryResendPurgeHistory:
    def __init__(self) -> None:
        self._records: list[ResendPurgeRecord] = []

    def add(self, record: ResendPurgeRecord) -> None:
        self._records.append(record)

    def list_recent(self, limit: int = 100) -> list[ResendPurgeRecord]:
        return sorted(self._records, key=lambda r: r.performed_at, reverse=True)[:limit]
