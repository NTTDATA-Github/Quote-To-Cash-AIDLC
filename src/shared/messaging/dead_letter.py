"""A Service Bus message that exhausted its delivery retries - a messaging-transport
concept (alongside `StoredEvent`), not something specific to any one module's domain.

Lives here, not inside the `deadletters` module (which re-exports it), because a real
adapter over `azure-servicebus` needs to construct and raise these without importing a
cloud SDK into `src.modules` - the "domain is framework-free" import-linter contract.
Same reasoning as `shared.monitoring.HealthPoint`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True)
class DeadLetter:
    """Deliberately thin - no payload, no customer/order data. `id` is a stable
    composite (source + event_id + dead_lettered_at), not a Service Bus sequence number
    - sequence numbers are only valid within one receive session, and this id has to
    survive from one page load to the next resend/purge click."""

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


class DeadLetterNotFound(Exception):
    pass
