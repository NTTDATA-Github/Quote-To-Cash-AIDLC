import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from src.modules.integration.webhooks_outbound.application.dispatch import (
    MAX_ATTEMPTS,
    WebhookDeliveryRetry,
    WebhookDispatchService,
)
from src.modules.integration.webhooks_outbound.application.ports import WebhookSendResult
from src.modules.integration.webhooks_outbound.domain.models import DeliveryStatus, WebhookEndpoint
from src.modules.integration.webhooks_outbound.infrastructure.memory import (
    InMemoryWebhookDeliveryRepository,
    InMemoryWebhookEndpointRepository,
)
from src.shared.eventsourcing import StoredEvent
from src.shared.secrets import EnvSecretStore
from src.shared.types import TenantId, WebhookEndpointId, generate_id


class _FakeSender:
    def __init__(self, success: bool) -> None:
        self.success = success
        self.calls: list[tuple[str, dict, bytes]] = []

    def send(self, url, headers, body):
        self.calls.append((url, headers, body))
        return WebhookSendResult(
            success=self.success,
            status_code=200 if self.success else 503,
            error=None if self.success else "boom",
        )


class _FakeOrders:
    def __init__(self, quote_id: str = "") -> None:
        self.quote_id = quote_id

    def get_operator_view(self, order_id: str):
        return SimpleNamespace(
            client_reference="PO-88213", status="SENT_TO_ERP", quote_id=self.quote_id
        )


class _FakeResellers:
    def __init__(self, contact_email: str | None = "reseller@example.com") -> None:
        self.contact_email = contact_email

    def get(self, tenant_id):
        return SimpleNamespace(tenant_id=tenant_id, contact_email=self.contact_email)


class _FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


def _event(event_type: str = "OrderSentToErp", tenant_id: str = "tnt_demo") -> StoredEvent:
    return StoredEvent(
        stream_id="ord_1",
        aggregate_type="Order",
        version=4,
        event_type=event_type,
        event_id=generate_id("evt"),
        occurred_at=datetime.now(UTC),
        payload={"order_id": "ord_1"},
        tenant_id=tenant_id,
    )


def _register_endpoint(
    endpoints: InMemoryWebhookEndpointRepository, secrets: EnvSecretStore, **overrides
) -> WebhookEndpoint:
    endpoint = WebhookEndpoint(
        endpoint_id=WebhookEndpointId(generate_id("whep")),
        tenant_id=TenantId("tnt_demo"),
        name="Procurement system",
        url="https://example.com/hooks",
        secret_ref="webhook-endpoint/test",
        event_types=None,
        is_active=True,
    )
    for key, value in overrides.items():
        setattr(endpoint, key, value)
    endpoints.add(endpoint)
    secrets.put_secret(endpoint.secret_ref, "whsec_test")
    return endpoint


def test_no_endpoints_is_a_noop() -> None:
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(),
    )
    service.handle(_event())  # must not raise


def test_ignores_non_dispatchable_event_types() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets)
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )
    service.handle(_event(event_type="OrderSubmitted"))
    assert sender.calls == []


def test_successful_delivery_signs_and_records_delivered() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    endpoint = _register_endpoint(endpoints, secrets)
    deliveries = InMemoryWebhookDeliveryRepository()
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=deliveries,
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )

    event = _event()
    service.handle(event)  # must not raise

    assert len(sender.calls) == 1
    url, headers, body = sender.calls[0]
    assert url == endpoint.url
    assert headers["X-Signature"].startswith("t=") and ",v1=" in headers["X-Signature"]
    parsed = json.loads(body)
    assert parsed["event"] == "OrderSentToErp"
    assert parsed["order"] == {"id": "ord_1", "number": "PO-88213", "status": "SENT_TO_ERP"}

    recorded = deliveries.find(endpoint.endpoint_id, event.event_id)
    assert recorded is not None
    assert recorded.status is DeliveryStatus.DELIVERED
    assert recorded.attempts == 1


def test_order_cancelled_is_dispatched() -> None:
    """Previously a documented gap — a cancellation never reached a reseller's webhook."""
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets)
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )
    service.handle(_event(event_type="OrderCancelled"))
    assert len(sender.calls) == 1
    assert json.loads(sender.calls[0][2])["event"] == "OrderCancelled"


def test_endpoint_not_subscribed_to_event_type_is_skipped() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets, event_types=frozenset({"OrderConfirmed"}))
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )
    service.handle(_event(event_type="OrderSentToErp"))
    assert sender.calls == []


def test_paused_endpoint_is_skipped() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets, is_active=False)
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )
    service.handle(_event())
    assert sender.calls == []


def test_transient_failure_raises_for_redrive_and_stays_retrying() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    endpoint = _register_endpoint(endpoints, secrets)
    deliveries = InMemoryWebhookDeliveryRepository()
    sender = _FakeSender(success=False)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=deliveries,
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )

    event = _event()
    with pytest.raises(WebhookDeliveryRetry):
        service.handle(event)

    recorded = deliveries.find(endpoint.endpoint_id, event.event_id)
    assert recorded is not None
    assert recorded.status is DeliveryStatus.RETRYING
    assert recorded.attempts == 1


def test_exhausted_retries_marks_failed_and_stops_raising() -> None:
    """Simulates Service Bus redelivering the same message MAX_ATTEMPTS times."""
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    endpoint = _register_endpoint(endpoints, secrets)
    deliveries = InMemoryWebhookDeliveryRepository()
    sender = _FakeSender(success=False)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=deliveries,
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )

    event = _event()
    for _ in range(MAX_ATTEMPTS - 1):
        with pytest.raises(WebhookDeliveryRetry):
            service.handle(event)

    service.handle(event)  # the MAX_ATTEMPTS-th attempt: FAILED, must not raise

    recorded = deliveries.find(endpoint.endpoint_id, event.event_id)
    assert recorded is not None
    assert recorded.status is DeliveryStatus.FAILED
    assert recorded.attempts == MAX_ATTEMPTS


def _dispatch_with_auth(auth_type, params: dict[str, str], auth_secret: str | None):  # type: ignore[no-untyped-def]
    from src.shared.erp_auth import AuthType

    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    overrides: dict = {"auth_type": AuthType(auth_type), "auth_params": params}
    if auth_secret is not None:
        overrides["auth_secret_ref"] = "webhook-endpoint-auth/test"
        secrets.put_secret("webhook-endpoint-auth/test", auth_secret)
    _register_endpoint(endpoints, secrets, **overrides)
    sender = _FakeSender(success=True)
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=sender,
        orders=_FakeOrders(),
    )
    service.handle(_event())
    assert len(sender.calls) == 1
    return sender.calls[0][1]


def test_api_key_auth_sends_the_header_next_to_the_signature() -> None:
    headers = _dispatch_with_auth(
        "API_KEY_HEADER", {"header_name": "X-Partner-Key"}, "partner-key-123"
    )
    assert headers["X-Partner-Key"] == "partner-key-123"
    assert headers["X-Signature"].startswith("t=")


def test_bearer_auth_sends_an_authorization_header() -> None:
    headers = _dispatch_with_auth("BEARER_TOKEN", {}, "tok-abc")
    assert headers["Authorization"] == "Bearer tok-abc"


def test_no_auth_sends_no_credential_header() -> None:
    headers = _dispatch_with_auth("NONE", {}, None)
    assert "Authorization" not in headers
    assert headers["X-Signature"].startswith("t=")


# --- BE-14: status-out email fallback ---


def test_status_email_sent_when_reseller_has_no_endpoint_at_all() -> None:
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderConfirmed"))
    assert len(emails.sent) == 1
    to, subject, body = emails.sent[0]
    assert to == "reseller@example.com"
    assert "PO-88213" in subject
    assert "confirmed" in body


def test_status_email_not_sent_for_an_adopted_order_with_no_quote_id() -> None:
    """ADR-0028 scope: an order this product only discovered in the ERP (`quote_id ==
    ""`) was never pushed through this reseller's PO flow — a mass first-sync reconcile
    sweep must not spam resellers who never expected an email from this product."""
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id=""),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderConfirmed"))
    assert emails.sent == []


def test_status_email_not_sent_when_event_type_is_not_news() -> None:
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderSentToErp"))
    assert emails.sent == []


def test_status_email_not_sent_when_endpoints_exist_but_opted_out_of_this_event() -> None:
    """Endpoints registered but none subscribed to this event type is the reseller's own
    choice, not a gap — only "no endpoint at all" falls back to email."""
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets, event_types=frozenset({"OrderClosed"}))
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderConfirmed"))
    assert emails.sent == []


def test_status_email_not_sent_on_successful_webhook_delivery() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets)
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderConfirmed"))
    assert emails.sent == []


def test_status_email_sent_exactly_once_after_webhook_retries_are_exhausted() -> None:
    endpoints = InMemoryWebhookEndpointRepository()
    secrets = EnvSecretStore()
    _register_endpoint(endpoints, secrets)
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=endpoints,
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=secrets,
        sender=_FakeSender(success=False),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    event = _event(event_type="OrderConfirmed")
    for _ in range(MAX_ATTEMPTS - 1):
        with pytest.raises(WebhookDeliveryRetry):
            service.handle(event)
        assert emails.sent == []  # not mid-retry

    service.handle(event)  # the MAX_ATTEMPTS-th attempt: exhausted, must not raise
    assert len(emails.sent) == 1


def test_status_email_includes_rejection_reason() -> None:
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(),
        email_sender=emails,
    )
    event = _event(event_type="OrderRejected")
    event.payload["reseller_message"] = "Unknown SKU NW-LAP-99"
    service.handle(event)
    assert len(emails.sent) == 1
    assert "Unknown SKU NW-LAP-99" in emails.sent[0][2]


def test_status_email_not_sent_without_a_reseller_contact_email() -> None:
    emails = _FakeEmailSender()
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
        resellers=_FakeResellers(contact_email=None),
        email_sender=emails,
    )
    service.handle(_event(event_type="OrderConfirmed"))
    assert emails.sent == []


def test_status_email_fallback_not_wired_is_a_noop() -> None:
    """Neither `resellers` nor `email_sender` passed — same behavior as before BE-14."""
    service = WebhookDispatchService(
        endpoints=InMemoryWebhookEndpointRepository(),
        deliveries=InMemoryWebhookDeliveryRepository(),
        secrets=EnvSecretStore(),
        sender=_FakeSender(success=True),
        orders=_FakeOrders(quote_id="qot_1"),
    )
    service.handle(_event(event_type="OrderConfirmed"))  # must not raise
