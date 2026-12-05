"""Azure Service Bus adapter (ADR-0023) — implements the `EventPublisher` port + a
consumer.

Ordering: `session_id=event.stream_id` plus the
topic's `support_ordering=true` (see `infra/azure/modules/messaging`). Routing:
`eventType` becomes a message application property, matched by each subscription's SQL
filter. There is no entity-level dedup (Service Bus
`requires_duplicate_detection=false`) —
redelivery is handled by the worker's
`_dedupe` wrapper (`src/worker/main.py`) against `processed_events`, not by the transport.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

from .envelope import from_json, to_json

if TYPE_CHECKING:
    from src.shared.eventsourcing import StoredEvent

    from .bus import MessageHandler

log = logging.getLogger(__name__)


def _credential(credential: Any | None, managed_identity_client_id: str | None) -> Any:
    if credential is not None:
        return credential
    from azure.identity import DefaultAzureCredential, ManagedIdentityCredential

    return (
        ManagedIdentityCredential(client_id=managed_identity_client_id)
        if managed_identity_client_id
        else DefaultAzureCredential()
    )


def _service_bus_client(
    namespace_fqdn: str,
    connection_string: str | None,
    credential: Any | None,
    managed_identity_client_id: str | None,
) -> Any:
    """SAS erp_instance string takes priority over managed identity — granting the
    `Azure Service Bus Data Sender/Receiver` RBAC roles needs
    `Microsoft.Authorization/roleAssignments/write`, which isn't always available (see
    `infra/azure/modules/messaging`'s "worker" authorization rule and ADR-0023).
    Managed identity stays supported for environments that do have that permission."""
    from azure.servicebus import ServiceBusClient

    if connection_string:
        return ServiceBusClient.from_connection_string(connection_string)
    return ServiceBusClient(
        fully_qualified_namespace=namespace_fqdn,
        credential=_credential(credential, managed_identity_client_id),
    )


class ServiceBusPublisher:
    """EventPublisher over a Service Bus topic with sessions enabled."""

    def __init__(
        self,
        namespace_fqdn: str,
        topic_name: str,
        client: Any | None = None,
        connection_string: str | None = None,
        credential: Any | None = None,
        managed_identity_client_id: str | None = None,
    ) -> None:
        if client is None:
            client = _service_bus_client(
                namespace_fqdn, connection_string, credential, managed_identity_client_id
            )
        self._client = client
        self._topic_name = topic_name

    def publish(self, events: list[StoredEvent]) -> None:
        from azure.servicebus import ServiceBusMessage

        with self._client.get_topic_sender(self._topic_name) as sender:
            for event in events:
                message = ServiceBusMessage(
                    to_json(event),
                    session_id=event.stream_id,
                    application_properties={"eventType": event.event_type},
                )
                sender.send_messages(message)


class ServiceBusConsumerRunner:
    """Receives from one session-enabled subscription and dispatches to a handler.

    On success the message is completed (deleted). On handler error, abandoned - left
    for Service Bus to redeliver - *unless* this was already the last allowed attempt
    (`message.delivery_count >= max_delivery_count`), in which case it's dead-lettered
    explicitly, with the real exception as the reason: Service Bus never gives the
    consumer a last receive to react to once delivery_count would exceed the max, it
    just routes straight to the dead-letter sub-queue on the broker side, so catching
    this one attempt early is the only way the reason is ever anything but Service Bus's
    own generic "MaxDeliveryCountExceeded". Handlers must be idempotent (dedupe on
    event_id) because delivery is at-least-once.
    """

    def __init__(
        self,
        namespace_fqdn: str,
        topic_name: str,
        subscription_name: str,
        handler: MessageHandler,
        max_delivery_count: int,
        client: Any | None = None,
        connection_string: str | None = None,
        credential: Any | None = None,
        managed_identity_client_id: str | None = None,
        max_wait_seconds: float = 10,
        idle_sleep_seconds: float = 2.0,
        sleep: Any = time.sleep,
    ) -> None:
        if client is None:
            client = _service_bus_client(
                namespace_fqdn, connection_string, credential, managed_identity_client_id
            )
        self._client = client
        self._topic_name = topic_name
        self._subscription_name = subscription_name
        self._handler = handler
        self._max_delivery_count = max_delivery_count
        self._max_wait_seconds = max_wait_seconds
        # run_forever's backoff when a poll finds nothing - without it, a session timeout
        # (NEXT_AVAILABLE_SESSION with no session ready) fails fast and the loop reopens a
        # fresh AMQP receiver immediately, over and over, across every consumer thread at
        # once. That's what the repeated `com.microsoft:timeout` churn on a quiet topic
        # turned out to be: not a flaky broker, just no pacing between empty polls.
        self._idle_sleep_seconds = idle_sleep_seconds
        self._sleep = sleep

    def poll_once(self) -> int:
        from azure.servicebus import NEXT_AVAILABLE_SESSION
        from azure.servicebus.exceptions import OperationTimeoutError, ServiceBusError

        # get_subscription_receiver() only builds a lazy receiver object — it doesn't open
        # a erp_instance by itself. The actual AMQP open + session lock happens on __enter__
        # (the `with receiver:` below), which is where "no session has a message ready
        # right now" actually surfaces in practice. Both are covered by the same try here
        # (not just around construction) — catching only the construction call meant every
        # empty poll crashed the thread with OperationTimeoutError instead of returning 0.
        processed = 0
        try:
            receiver = self._client.get_subscription_receiver(
                topic_name=self._topic_name,
                subscription_name=self._subscription_name,
                session_id=NEXT_AVAILABLE_SESSION,
                max_wait_time=self._max_wait_seconds,
            )
            with receiver:
                for message in receiver.receive_messages(max_wait_time=self._max_wait_seconds):
                    event = from_json(str(message))
                    try:
                        self._handler(event)
                    except Exception as exc:
                        log.exception(
                            "handler failed for event_id=%s event_type=%s; left for redrive",
                            event.event_id,
                            event.event_type,
                        )
                        if message.delivery_count >= self._max_delivery_count:
                            receiver.dead_letter_message(
                                message,
                                reason=type(exc).__name__,
                                error_description=str(exc)[:500],
                            )
                        else:
                            receiver.abandon_message(message)
                        processed += 1
                        continue
                    receiver.complete_message(message)
                    processed += 1
        except (OperationTimeoutError, ServiceBusError):
            return 0  # no session has a message ready right now
        return processed

    def run_forever(self) -> None:  # pragma: no cover - long-running loop
        while True:
            if self.poll_once() == 0:
                self._sleep(self._idle_sleep_seconds)
