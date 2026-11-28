"""Ports the dead-letter module depends on (implemented in infrastructure/).

Deliberately Service-Bus-agnostic: neither port mentions a sequence number, a lock token,
or a sub-queue — those are Azure SDK mechanics the real adapter (a later slice) has to
deal with internally, not something the application layer or tests should know about.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..domain.models import DeadLetter, DeadLetterCluster, ResendPurgeRecord


class DeadLetterQueue(Protocol):
    def list_dead_letters(self) -> list[DeadLetter]: ...

    def resend(self, dead_letter_id: str) -> None:
        """Redelivers the message to its topic and removes it from the dead-letter queue.
        Raises `DeadLetterNotFound` if it's gone (resent, purged, or expired) since the
        caller last listed."""
        ...

    def purge(self, dead_letter_id: str) -> None:
        """Discards the message permanently. Raises `DeadLetterNotFound` the same way."""
        ...


class ResendPurgeHistoryRepository(Protocol):
    def add(self, record: ResendPurgeRecord) -> None: ...
    def list_recent(self, limit: int = 100) -> list[ResendPurgeRecord]: ...


class DeadLetterClusterer(Protocol):
    """Groups dead letters by likely shared root cause. Never raises - on any failure
    (no provider configured, a provider error, an answer that doesn't validate), falls
    back to the rule-based clusterer for the whole batch (see domain/clustering.py)."""

    def cluster(self, dead_letters: list[DeadLetter]) -> list[DeadLetterCluster]: ...
