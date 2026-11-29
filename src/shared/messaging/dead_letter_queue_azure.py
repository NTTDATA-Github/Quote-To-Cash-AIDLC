"""Azure Service Bus implementation of the dead-letter module's `DeadLetterQueue` port -
lists, resends, and purges messages straight from each subscription's own
`$DeadLetterQueue` sub-queue. There is one topic and five subscriptions in this
platform (see infra/azure/locals.tf); each subscription's dead-letter sub-queue is a
separate, independent queue - a message dead-lettered from `order-delivery` never shows
up under `webhook-dispatch`.

Lives under `shared` (not inside `deadletters`), same reason as every other azure-*
adapter: a module may never import a cloud SDK directly (the "domain is framework-free"
import-linter contract). `DeadLetter` lives in `shared` for exactly the same reason -
see `dead_letter.py`.

`DeadLetter.id` is "{source}_{event_id}_{dead_lettered_at.isoformat()}". `resend`/`purge`
only need `source` from it (to pick the subscription) - the rest of the id is matched as
a whole, by reconstructing it for each scanned message and comparing (see `_scan_for`),
never by re-deriving and comparing just `event_id`. event_id alone used to seem
unambiguous (a generated id has exactly one "_"), but it isn't: the same event_id can be
dead-lettered more than once in one subscription whenever a still-broken message gets
resent, and matching on event_id alone then risks acting on whichever instance the scan
reaches first, not the one actually asked for - confirmed the hard way against staging
with a test message resent while deliberately still malformed. `resend`/`purge` never
trust a cached sequence number either (DeadLetter.id's own docstring is explicit that a
sequence number is only valid within one receive session), they always do a fresh scan.

Validated against a real deployed workspace (staging) - list/resend/purge, the RBAC gap
on the api container's managed identity that made list_dead_letters() silently return []
regardless of what was actually dead-lettered, and the event_id-matching bug above were
all found and fixed this way, not by inspection. `reason`/`description` read
`dead_letter_reason`/`dead_letter_error_description` directly - the worker populates
those with the real exception via an explicit `dead_letter_message` call on a message's
last allowed attempt (see azure.py's ServiceBusConsumerRunner), confirmed against the
installed SDK's actual method signatures, not assumed.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from .dead_letter import DeadLetter, DeadLetterNotFound
from .envelope import from_json

if TYPE_CHECKING:
    from collections.abc import Sequence

log = logging.getLogger("messaging")

# Scanning for one specific id reads messages off the real queue (locking each one) and
# abandons every non-match to put it straight back - a resend/purge click should never
# search forever if something is very wrong upstream.
_MAX_SCANNED = 500
_SCAN_BATCH = 20
_SCAN_WAIT_SECONDS = 5


def _to_dead_letter(message: Any, source: str) -> DeadLetter:
    event = from_json(str(message))
    # Same collapse for both fields - see the module docstring's ponytail note.
    when = message.enqueued_time_utc
    dead_letter_id = f"{source}_{event.event_id}_{when.isoformat()}"
    return DeadLetter(
        id=dead_letter_id,
        source=source,
        event_id=event.event_id,
        event_type=event.event_type,
        stream_id=event.stream_id,
        reason=message.dead_letter_reason,
        description=message.dead_letter_error_description,
        delivery_count=message.delivery_count or 0,
        enqueued_at=when,
        dead_lettered_at=when,
    )


def _source_of(dead_letter_id: str) -> str:
    """The id's leading `{source}_` segment - the only part needed to pick which
    subscription's dead-letter sub-queue to open. `resend`/`purge` used to also pull
    `event_id` back out here and match on that alone, dropping the timestamp - if the
    same event_id is ever dead-lettered twice in one subscription (a message that's
    resent while still broken, confirmed the hard way), that made both operations
    ambiguous: whichever instance the scan reached first, not necessarily the one asked
    for. `_scan_for` now matches the full id instead (see `_to_dead_letter`), which is
    unambiguous regardless of how many times the same event has been dead-lettered."""
    if "_" not in dead_letter_id:
        raise DeadLetterNotFound(dead_letter_id)
    return dead_letter_id.split("_", 1)[0]


class AzureServiceBusDeadLetterQueue:
    """Same construction convention as `ServiceBusPublisher`/`ServiceBusConsumerRunner`
    (azure.py) - `client` is for tests; production passes `namespace_fqdn` and lets it
    build its own client lazily."""

    def __init__(
        self,
        namespace_fqdn: str,
        topic_name: str,
        subscription_names: Sequence[str],
        client: Any | None = None,
        connection_string: str | None = None,
        credential: Any | None = None,
        managed_identity_client_id: str | None = None,
    ) -> None:
        if client is None:
            from .azure import _service_bus_client

            client = _service_bus_client(
                namespace_fqdn, connection_string, credential, managed_identity_client_id
            )
        self._client = client
        self._topic_name = topic_name
        self._subscription_names = tuple(subscription_names)

    def list_dead_letters(self) -> list[DeadLetter]:
        """Peeks (never locks/removes) every subscription's dead-letter sub-queue.
        Peeking can't see the modified properties_to_modify payload on every SDK
        version in quite the same way a receive does in all cases - if `reason`/
        `description` ever look stale here relative to resend/purge's own receive-based
        view, that's the first thing to check."""
        from azure.servicebus import ServiceBusSubQueue

        out: list[DeadLetter] = []
        for source in self._subscription_names:
            try:
                receiver = self._client.get_subscription_receiver(
                    topic_name=self._topic_name,
                    subscription_name=source,
                    sub_queue=ServiceBusSubQueue.DEAD_LETTER,
                )
                with receiver:
                    start = 0
                    while True:
                        batch = receiver.peek_messages(
                            max_message_count=_SCAN_BATCH, sequence_number=start
                        )
                        if not batch:
                            break
                        out.extend(_to_dead_letter(m, source) for m in batch)
                        start = batch[-1].sequence_number + 1
            except Exception:
                log.exception("failed to peek dead letters for subscription=%s", source)
        return out

    def resend(self, dead_letter_id: str) -> None:
        source = _source_of(dead_letter_id)
        receiver = self._dlq_receiver(source)
        # The receiver must stay open for the whole operation - completing the
        # original only after the resend succeeds would need a second receive to
        # re-lock it (the lock from the scan below may have expired by then), so this
        # one `with` spans find -> forward -> complete.
        with receiver:
            message = self._scan_for(receiver, dead_letter_id, source)
            from azure.servicebus import ServiceBusMessage

            forward = ServiceBusMessage(
                str(message),
                session_id=message.session_id,
                application_properties=dict(message.application_properties or {}),
            )
            with self._client.get_topic_sender(self._topic_name) as sender:
                sender.send_messages(forward)
            receiver.complete_message(message)

    def purge(self, dead_letter_id: str) -> None:
        source = _source_of(dead_letter_id)
        receiver = self._dlq_receiver(source)
        with receiver:
            message = self._scan_for(receiver, dead_letter_id, source)
            receiver.complete_message(message)

    def _dlq_receiver(self, source: str) -> Any:
        from azure.servicebus import ServiceBusSubQueue

        return self._client.get_subscription_receiver(
            topic_name=self._topic_name,
            subscription_name=source,
            sub_queue=ServiceBusSubQueue.DEAD_LETTER,
        )

    def _scan_for(self, receiver: Any, dead_letter_id: str, source: str) -> Any:
        """Scans this one subscription's dead-letter sub-queue (on the receiver the
        caller already opened and keeps open), abandoning every message that isn't the
        one asked for so it goes straight back - never trusts a cached sequence number
        across page loads (see the module docstring). Matches the full id (not just
        event_id - see `_source_of`), so a repeatedly-resent, still-broken event can't
        make this pick the wrong one of its several dead-lettered instances."""
        from azure.servicebus.exceptions import OperationTimeoutError, ServiceBusError

        scanned = 0
        try:
            while scanned < _MAX_SCANNED:
                batch = receiver.receive_messages(
                    max_message_count=_SCAN_BATCH, max_wait_time=_SCAN_WAIT_SECONDS
                )
                if not batch:
                    break
                for message in batch:
                    scanned += 1
                    if _to_dead_letter(message, source).id == dead_letter_id:
                        return message
                    receiver.abandon_message(message)
        except (OperationTimeoutError, ServiceBusError) as e:
            raise DeadLetterNotFound(dead_letter_id) from e
        raise DeadLetterNotFound(dead_letter_id)
