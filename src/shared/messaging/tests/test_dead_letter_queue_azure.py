"""Unit tests for the real dead-letter queue adapter (see its own module docstring for
the assumptions this can't verify without a deployed workspace).

Same convention as test_azure.py: skip rather than fail where azure-servicebus isn't
installed, fake only the network-touching client/receiver, never azure.servicebus's own
types.
"""

from __future__ import annotations

import pytest

from src.shared.eventsourcing import StoredEvent
from src.shared.messaging.dead_letter import DeadLetterNotFound
from src.shared.messaging.dead_letter_queue_azure import AzureServiceBusDeadLetterQueue, _source_of
from src.shared.messaging.envelope import to_json

pytest.importorskip("azure.servicebus")

from datetime import UTC, datetime  # noqa: E402


def _event(
    event_id: str = "evt_1", event_type: str = "OrderSentToErp", stream_id: str = "ord_1"
) -> StoredEvent:
    return StoredEvent(
        stream_id=stream_id,
        aggregate_type="Order",
        version=1,
        event_type=event_type,
        event_id=event_id,
        occurred_at=datetime.now(UTC),
        payload={},
        tenant_id="tnt_demo",
        correlation_id=None,
    )


class _FakeMessage:
    def __init__(
        self,
        event: StoredEvent,
        *,
        sequence_number: int = 1,
        delivery_count: int = 5,
        application_properties: dict[str, str] | None = None,
        dead_letter_reason: str | None = "MaxDeliveryCountExceeded",
        dead_letter_error_description: str | None = "generic",
    ) -> None:
        self._body = to_json(event)
        self.session_id = event.stream_id
        self.sequence_number = sequence_number
        self.delivery_count = delivery_count
        self.enqueued_time_utc = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)
        self.application_properties = {
            "eventType": event.event_type,
            **(application_properties or {}),
        }
        self.dead_letter_reason = dead_letter_reason
        self.dead_letter_error_description = dead_letter_error_description

    def __str__(self) -> str:
        return self._body


class _FakeDlqReceiver:
    def __init__(self, messages: list[_FakeMessage]) -> None:
        self._first_batch: list[_FakeMessage] | None = list(messages)
        self.completed: list[_FakeMessage] = []
        self.abandoned: list[_FakeMessage] = []

    def __enter__(self) -> _FakeDlqReceiver:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def peek_messages(self, max_message_count: int, sequence_number: int = 0) -> list[_FakeMessage]:
        if sequence_number > 0 or self._first_batch is None:
            return []
        batch, self._first_batch = self._first_batch, None
        return batch[:max_message_count]

    def receive_messages(self, max_message_count: int, max_wait_time: float) -> list[_FakeMessage]:
        if self._first_batch is None:
            return []
        batch, self._first_batch = self._first_batch, None
        return batch[:max_message_count]

    def complete_message(self, message: _FakeMessage) -> None:
        self.completed.append(message)

    def abandon_message(self, message: _FakeMessage) -> None:
        self.abandoned.append(message)


class _FakeTopicSender:
    def __init__(self, sent: list[object]) -> None:
        self._sent = sent

    def __enter__(self) -> _FakeTopicSender:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def send_messages(self, message: object) -> None:
        self._sent.append(message)


class _FakeClient:
    def __init__(self, receiver: _FakeDlqReceiver) -> None:
        self._receiver = receiver
        self.sent: list[object] = []

    def get_subscription_receiver(self, **_kwargs: object) -> _FakeDlqReceiver:
        return self._receiver

    def get_topic_sender(self, topic_name: str) -> _FakeTopicSender:
        return _FakeTopicSender(self.sent)


def test_source_of_reads_the_leading_hyphenated_segment() -> None:
    dead_letter_id = "order-delivery_evt_abc123_2026-11-29T10:00:00+00:00"
    assert _source_of(dead_letter_id) == "order-delivery"


def test_source_of_an_id_with_no_underscore_raises_not_found() -> None:
    with pytest.raises(DeadLetterNotFound):
        _source_of("not-a-valid-id")


def test_list_dead_letters_peeks_and_never_completes_or_abandons() -> None:
    message = _FakeMessage(_event(event_id="evt_1"), dead_letter_reason="TimedOut")
    receiver = _FakeDlqReceiver([message])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )

    out = queue.list_dead_letters()

    assert len(out) == 1
    dl = out[0]
    assert dl.source == "order-delivery"
    assert dl.event_id == "evt_1"
    assert dl.stream_id == "ord_1"
    assert dl.reason == "TimedOut"
    assert dl.id == f"order-delivery_evt_1_{message.enqueued_time_utc.isoformat()}"
    assert receiver.completed == []
    assert receiver.abandoned == []


def test_list_dead_letters_reads_the_real_dead_letter_reason_the_worker_set() -> None:
    message = _FakeMessage(
        _event(),
        dead_letter_reason="KeyError",
        dead_letter_error_description="missing shipToAddress",
    )
    receiver = _FakeDlqReceiver([message])
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net",
        "platform-domain-events",
        ["order-delivery"],
        client=_FakeClient(receiver),
    )

    (dl,) = queue.list_dead_letters()

    assert dl.reason == "KeyError"
    assert dl.description == "missing shipToAddress"


def test_resend_forwards_the_original_body_and_session_then_completes_it() -> None:
    event = _event(event_id="evt_target", stream_id="ord_42")
    message = _FakeMessage(event)
    receiver = _FakeDlqReceiver([message])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )
    dead_letter_id = f"order-delivery_evt_target_{message.enqueued_time_utc.isoformat()}"

    queue.resend(dead_letter_id)

    (forwarded,) = client.sent
    assert forwarded.session_id == "ord_42"
    assert forwarded.application_properties["eventType"] == "OrderSentToErp"
    assert receiver.completed == [message]
    assert receiver.abandoned == []


def test_purge_completes_without_forwarding_anything() -> None:
    event = _event(event_id="evt_target")
    message = _FakeMessage(event)
    receiver = _FakeDlqReceiver([message])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )
    dead_letter_id = f"order-delivery_evt_target_{message.enqueued_time_utc.isoformat()}"

    queue.purge(dead_letter_id)

    assert client.sent == []
    assert receiver.completed == [message]


def test_scan_abandons_non_matching_messages_before_finding_the_target() -> None:
    other = _FakeMessage(_event(event_id="evt_other"))
    target = _FakeMessage(_event(event_id="evt_target"))
    receiver = _FakeDlqReceiver([other, target])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )
    dead_letter_id = f"order-delivery_evt_target_{target.enqueued_time_utc.isoformat()}"

    queue.purge(dead_letter_id)

    assert receiver.abandoned == [other]
    assert receiver.completed == [target]


def test_purge_disambiguates_two_dead_letters_sharing_an_event_id() -> None:
    """A still-broken message that gets resent is dead-lettered again under the same
    event_id, at a different enqueued_time_utc - exactly what happened against staging.
    older is scanned first: matching by event_id alone (the bug) would match and purge
    it immediately, even though newer's full id is the one actually asked for. Matching
    the full id must skip older and purge only newer."""
    older = _FakeMessage(_event(event_id="evt_dup"))
    older.enqueued_time_utc = datetime(2026, 11, 29, 10, 0, tzinfo=UTC)
    newer = _FakeMessage(_event(event_id="evt_dup"))
    newer.enqueued_time_utc = datetime(2026, 11, 29, 10, 5, tzinfo=UTC)
    receiver = _FakeDlqReceiver([older, newer])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )
    newer_id = f"order-delivery_evt_dup_{newer.enqueued_time_utc.isoformat()}"

    queue.purge(newer_id)

    assert receiver.abandoned == [older]
    assert receiver.completed == [newer]


def test_resend_an_unknown_id_raises_not_found() -> None:
    receiver = _FakeDlqReceiver([])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )

    with pytest.raises(DeadLetterNotFound):
        queue.resend("order-delivery_evt_missing_2026-11-29T10:00:00+00:00")


def test_a_malformed_id_raises_not_found_rather_than_a_raw_value_error() -> None:
    receiver = _FakeDlqReceiver([])
    client = _FakeClient(receiver)
    queue = AzureServiceBusDeadLetterQueue(
        "ns.servicebus.windows.net", "platform-domain-events", ["order-delivery"], client=client
    )

    with pytest.raises(DeadLetterNotFound):
        queue.resend("not-a-valid-id")
