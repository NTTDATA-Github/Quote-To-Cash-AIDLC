"""WebhookDispatchService — the `webhook-dispatch` consumer.

Consumes any event in `DISPATCHABLE_EVENT_TYPES`, signs a payload per the design's own
verification spec (WebhookEndpoints.dc.html: `X-Signature: t=<ts>,v1=<hmac>` over
`"{ts}.{body}"`), and POSTs it to every active, subscribed endpoint for the event's tenant.

One Service Bus message can fan out to several endpoints. If ANY of them still needs a retry, the
whole handler raises so Service Bus redelivers the message — which re-sends to every endpoint,
including ones that already succeeded. That's a real tradeoff (a receiver can see the same
event twice), not an oversight: avoiding it needs per-endpoint retry state independent of
the message's own redelivery, which is real, separable follow-up work. Webhook receivers
are expected to handle at-least-once delivery anyway (the signature lets them dedupe on
eventId themselves), same as every other consumer in this system.
"""

from __future__ import annotations

import json
import logging
import time
from typing import TYPE_CHECKING, Protocol

from src.modules.integration.webhooks_inbound.domain.signature import compute_signature
from src.shared.erp_auth import AuthConfig, apply_auth
from src.shared.types import TenantId, generate_id

from ..domain.models import DISPATCHABLE_EVENT_TYPES, DeliveryStatus, WebhookDelivery

if TYPE_CHECKING:
    from src.modules.reference.tenancy.application.ports import ResellerRepository
    from src.shared.email.client import EmailSender
    from src.shared.eventsourcing import StoredEvent
    from src.shared.secrets import SecretStore

    from .ports import WebhookDeliveryRepository, WebhookEndpointRepository, WebhookSender

MAX_ATTEMPTS = 5  # mirrors messaging-topology.md's locked max delivery count

log = logging.getLogger("webhook-dispatch")

# BE-14's status-out: only these are news worth emailing a reseller who has no working
# webhook. OrderSentToErp/OrderRetrying are mid-flight, not an outcome (the ticket is
# explicit: the first email after a PO should be the ERP's CONFIRMED, not the bare
# submission); ShipmentRecorded/InvoiceRecorded are a different, not-yet-asked-for notice.
EMAIL_STATUS_EVENT_TYPES = frozenset(
    {"OrderConfirmed", "OrderClosed", "OrderRejected", "OrderCancelled"}
)

_STATUS_EMAIL_PHRASE = {
    "OrderConfirmed": "has been confirmed",
    "OrderClosed": "has been completed",
    "OrderRejected": "could not be processed",
    "OrderCancelled": "has been cancelled",
}


class OrderSummaryReader(Protocol):
    """The fields the webhook body and the status-email fallback need beyond what's on
    the event itself — kept narrow so this module doesn't depend on the whole
    projections store's query surface."""

    def get_operator_view(
        self, order_id: str
    ) -> object | None: ...  # duck-typed: .client_reference, .status, .quote_id


class WebhookDeliveryRetry(Exception):
    """Raised when at least one endpoint still needs a retry, so Service Bus redelivers it."""


class WebhookDispatchService:
    def __init__(
        self,
        *,
        endpoints: WebhookEndpointRepository,
        deliveries: WebhookDeliveryRepository,
        secrets: SecretStore,
        sender: WebhookSender,
        orders: OrderSummaryReader,
        resellers: ResellerRepository | None = None,
        email_sender: EmailSender | None = None,
    ) -> None:
        self._endpoints = endpoints
        self._deliveries = deliveries
        self._secrets = secrets
        self._sender = sender
        self._orders = orders
        # BE-14's status-out fallback. Both optional (default None): a caller that
        # doesn't wire them simply gets no fallback email, same behavior as before this
        # ticket — not a required dependency of this service's core job.
        self._resellers = resellers
        self._email_sender = email_sender

    def handle(self, event: StoredEvent) -> None:
        if event.event_type not in DISPATCHABLE_EVENT_TYPES or event.tenant_id is None:
            return

        tenant_id = TenantId(event.tenant_id)
        order_id = str(event.payload.get("order_id") or event.stream_id)
        all_endpoints = self._endpoints.list_by_tenant(tenant_id)
        targets = [e for e in all_endpoints if e.subscribes_to(event.event_type)]
        if not targets:
            # Endpoints exist but none subscribed to this event type is the reseller's
            # own opt-out, not a gap — only "no endpoint at all" falls back to email.
            if not all_endpoints:
                self._send_status_email(tenant_id, order_id, event)
            return

        body = self._build_body(event, order_id)
        raw_body = json.dumps(body).encode("utf-8")

        still_retrying: list[str] = []
        delivered_any = False
        for endpoint in targets:
            delivery = self._deliveries.find(
                endpoint.endpoint_id, event.event_id
            ) or WebhookDelivery(
                delivery_id=generate_id("whdlv"),
                endpoint_id=endpoint.endpoint_id,
                tenant_id=tenant_id,
                order_id=order_id,
                event_type=event.event_type,
                event_id=event.event_id,
                occurred_at=event.occurred_at,
                status=DeliveryStatus.RETRYING,
                attempts=0,
                last_response=None,
                payload=body,
            )
            self._attempt(endpoint, delivery, raw_body)
            self._deliveries.upsert(delivery)
            if delivery.status is DeliveryStatus.RETRYING:
                still_retrying.append(endpoint.name)
            elif delivery.status is DeliveryStatus.DELIVERED:
                delivered_any = True

        if still_retrying:
            # Mid-retry: don't email yet, and don't email again on the next redelivery
            # either — only the terminal call below (no RETRYING left) decides that.
            raise WebhookDeliveryRetry(
                f"{len(still_retrying)} endpoint(s) still retrying: {', '.join(still_retrying)}"
            )
        if not delivered_any:
            self._send_status_email(tenant_id, order_id, event)

    def _send_status_email(self, tenant_id: TenantId, order_id: str, event: StoredEvent) -> None:
        """BE-14's status-out: a reseller with no working webhook still hears about an
        order's status change, by email instead. Gated to pushed orders only
        (`quote_id` set) — an order this product only *adopted* from the ERP
        (`observe_erp_order`, `quote_id == ""`) was never this reseller's PO through this
        product, and the very first reconcile sweep that discovers a batch of existing ERP
        orders would otherwise mass-email resellers who never expected to hear from it
        (ADR-0028 scope: this ticket's email loop is the push/quote-to-order path)."""
        if event.event_type not in EMAIL_STATUS_EVENT_TYPES:
            return
        if self._resellers is None or self._email_sender is None:
            return
        view = self._orders.get_operator_view(order_id)
        if view is None or not getattr(view, "quote_id", ""):
            return
        reseller = self._resellers.get(tenant_id)
        if reseller is None or not reseller.contact_email:
            return
        reference = getattr(view, "client_reference", "") or order_id
        phrase = _STATUS_EMAIL_PHRASE.get(event.event_type, "has a status update")
        subject = f"Order {reference} {phrase}"
        body = f"Your order {reference} {phrase}."
        if event.event_type == "OrderRejected":
            reason = event.payload.get("reseller_message") or event.payload.get("reason_code")
            if reason:
                body += f"\n\nReason: {reason}"
        try:
            self._email_sender.send(reseller.contact_email, subject, body)
        except Exception:
            # A transient SMTP failure shouldn't dead-letter an otherwise-successfully-
            # processed webhook event — same reasoning as swallowing delivery failures
            # into DeliveryStatus.FAILED rather than raising.
            log.exception("status email failed for order %s", order_id)

    def _attempt(self, endpoint, delivery: WebhookDelivery, raw_body: bytes) -> None:
        secret = self._secrets.get_secret(endpoint.secret_ref)
        timestamp = str(int(time.time()))
        signature = (
            f"t={timestamp},v1={compute_signature(secret, f'{timestamp}.'.encode() + raw_body)}"
        )
        # The credential the receiver asked for (if any) goes alongside the signature.
        auth_secret = (
            self._secrets.get_secret(endpoint.auth_secret_ref) if endpoint.auth_secret_ref else None
        )
        applied = apply_auth(
            AuthConfig(auth_type=endpoint.auth_type, params=dict(endpoint.auth_params)),
            auth_secret,
        )
        result = self._sender.send(
            endpoint.url,
            {"Content-Type": "application/json", "X-Signature": signature, **applied.headers},
            raw_body,
        )
        delivery.attempts += 1
        if result.success:
            delivery.status = DeliveryStatus.DELIVERED
            delivery.last_response = f"{result.status_code} OK"
            return
        delivery.last_response = result.error or (
            f"HTTP {result.status_code}" if result.status_code is not None else "network error"
        )
        delivery.status = (
            DeliveryStatus.FAILED if delivery.attempts >= MAX_ATTEMPTS else DeliveryStatus.RETRYING
        )

    def resend_order(self, order_id: str) -> int:
        """BE-07: re-send every delivery of this order that is not currently DELIVERED,
        through the same endpoint, same signed body (`delivery.payload`, re-serialized)
        and the same `eventId` so a reseller that dedupes on it sees nothing new — the
        "resend this order's update" operator action, not a new delivery attempt record.
        Returns how many were delivered just now. Skips a delivery whose endpoint was
        since removed or paused."""
        delivered = 0
        for delivery in self._deliveries.list_all():
            if delivery.order_id != order_id or delivery.status is DeliveryStatus.DELIVERED:
                continue
            endpoint = self._endpoints.get(delivery.endpoint_id)
            if endpoint is None or not endpoint.is_active:
                continue
            raw_body = json.dumps(delivery.payload).encode("utf-8")
            self._attempt(endpoint, delivery, raw_body)
            self._deliveries.upsert(delivery)
            if delivery.status is DeliveryStatus.DELIVERED:
                delivered += 1
        return delivered

    def _build_body(self, event: StoredEvent, order_id: str) -> dict:
        # order.status is the LATEST known status as of dispatch time, not necessarily
        # the one this specific event set — projections.fifo and webhook-dispatch.fifo
        # are independent consumers racing on the same topic, so a fast-moving order can
        # be one status further along by the time this reads it. event.event / eventId
        # are the authoritative "what happened, and when" signal; order.status is a
        # convenience snapshot, same eventually-consistent tradeoff as the rest of the
        # read side (e.g. the reconcile sweeper).
        view = self._orders.get_operator_view(order_id)
        order_body: dict[str, object] = {"id": order_id}
        if view is not None:
            order_body["number"] = view.client_reference  # type: ignore[attr-defined]
            order_body["status"] = view.status  # type: ignore[attr-defined]
        return {
            "event": event.event_type,
            "eventId": event.event_id,
            "occurredAt": event.occurred_at.isoformat(),
            "order": order_body,
        }
