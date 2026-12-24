"""BE-07: projects one order's raw event stream + its webhook deliveries into the
operator UI's narrative timeline (`ui/src/data/orders/types.ts`'s `OrderEvent` union).

Pure (no I/O) and lives in the API layer, not `sales` or `integration`, because it reads
both an order's domain events and its webhook deliveries — `sales` may not import
`integration` (lint-imports), and this join is read-side presentation, not domain logic.

A GraphQL union would need the UI to write an inline fragment per `kind` for fields this
console only ever displays, never re-queries selectively — so each event is returned
flattened, with only the fields its own `kind` uses set; the rest stay null, same shape as
the frontend's own discriminated union once the client narrows on `kind`.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import strawberry

from src.modules.integration.webhooks_outbound.domain.models import DeliveryStatus

if TYPE_CHECKING:
    from src.modules.integration.webhooks_outbound.domain.models import WebhookDelivery
    from src.shared.eventsourcing import StoredEvent

# OrderState -> the UI's five-value status, used only to label a "status_read"/"update_sent"
# entry in the narrative. Deliberately the same precedence as `_display_status` in
# schema.py minus the conflict/delivery inputs, which don't apply to a single past event.
_STATE_TO_UI = {
    "REJECTED": "rejected",
    "CLOSED": "closed",
    "CANCELLED": "closed",
    "CONFIRMED": "confirmed",
}


def _ui_status(state: str) -> str | None:
    return _STATE_TO_UI.get(state, "waiting" if state else None)


_HTTP_STATUS_RE = re.compile(r"\b(\d{3})\b")


def _http_status(last_response: str | None) -> int | None:
    """`last_response` is a formatted note ("200 OK", "HTTP 404", "network error"), not a
    structured code — no schema change for this: parse the one case that has one."""
    if not last_response:
        return None
    match = _HTTP_STATUS_RE.search(last_response)
    return int(match.group(1)) if match else None


def _short_endpoint_url(url: str) -> str:
    """ "Shortened endpoint URL, safe to show" (ui/src/data/orders/types.ts) — host plus a
    trimmed path, never query params (a signed URL can carry a token there)."""
    if not url:
        return ""
    without_scheme = url.split("://", 1)[-1]
    host, _, path = without_scheme.partition("/")
    if not path:
        return host
    return f"{host}/…{path[-12:]}" if len(path) > 16 else f"{host}/{path}"


def _line_qty(line: dict) -> float:
    try:
        return float(line.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0.0


@strawberry.type
class DeliveryEvent:
    endpoint_id: str
    endpoint: str
    state: str  # "delivered" | "failed"
    at: str
    attempts: int
    http_status: int | None = None
    # BE-07 open question, resolved: no real backoff schedule is computed or stored
    # anywhere today (redelivery is the queue's own at-least-once retry, not a time this
    # app picks) — always None until one exists; see the ticket write-up.
    next_attempt_at: str | None = None


@strawberry.type
class TimelineEvent:
    id: str
    at: str
    kind: str
    channel: str | None = None
    lines: int | None = None
    units: int | None = None
    summary: str | None = None
    erp_name: str | None = None
    erp_order_number: str | None = None
    where: str | None = None
    setup_used: str | None = None
    request: str | None = None
    status: str | None = None
    native_value: str | None = None
    reason: str | None = None
    deliveries: list[DeliveryEvent] | None = None
    # `from` is a Python keyword — exposed to GraphQL (and the UI) as `from`.
    from_: strawberry.Private[str | None] = None

    @strawberry.field(name="from")
    def from_reseller(self) -> str | None:
        return self.from_


def _group_by_event_id(deliveries: list[WebhookDelivery]) -> dict[str, list[WebhookDelivery]]:
    groups: dict[str, list[WebhookDelivery]] = {}
    for d in deliveries:
        groups.setdefault(d.event_id, []).append(d)
    return groups


def build_order_timeline(
    events: list[StoredEvent],
    deliveries: list[WebhookDelivery],
    *,
    reseller_name: str,
    erp_name: str,
    connection_label: str,
    setup_used: str,
    endpoint_urls: dict[str, str],
) -> list[TimelineEvent]:
    out: list[TimelineEvent] = []

    for e in events:
        at = e.occurred_at.isoformat()
        payload = e.payload
        if e.event_type == "OrderSubmitted":
            lines = payload.get("lines", [])
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="received",
                    from_=reseller_name,
                    channel="Through their order API.",
                    lines=len(lines),
                    units=round(sum(_line_qty(line) for line in lines)),
                )
            )
        elif e.event_type == "OrderObserved":
            lines = payload.get("lines", [])
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="received",
                    from_=erp_name or "the ERP",
                    channel="Already existed in the ERP; adopted during discovery.",
                    lines=len(lines),
                    units=round(sum(_line_qty(line) for line in lines)),
                )
            )
        elif e.event_type == "OrderValidated":
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="checked",
                    summary="The reseller's binding to this ERP connection was verified.",
                )
            )
        elif e.event_type == "OrderSentToErp":
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="sent",
                    erp_name=erp_name,
                    erp_order_number=str(payload.get("erp_order_id") or ""),
                    where=connection_label,
                    setup_used=setup_used,
                    request=str(payload.get("request_body") or "") or None,
                )
            )
        elif e.event_type in ("OrderConfirmed", "OrderClosed"):
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="status_read",
                    erp_name=erp_name,
                    status="confirmed" if e.event_type == "OrderConfirmed" else "closed",
                    native_value=str(payload.get("native_value") or ""),
                )
            )
        elif e.event_type == "OrderCancelled":
            # Only came from a real ERP status read if `native_value` was captured —
            # otherwise this is an operator-initiated `cancelOrder`, which never touched
            # the ERP (see `_require_role("ORDER_OPS")` mutation; no adapter call there).
            came_from_erp = bool(payload.get("native_value"))
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="refused",
                    erp_name=erp_name if came_from_erp else "",
                    reason=str(payload.get("reason") or ""),
                )
            )
        elif e.event_type == "OrderRejected":
            # Only `erp_rejected` means the ERP itself refused it; other reasons (e.g. the
            # connection being unavailable) never reached the ERP, so don't name it as if
            # it judged the order.
            rejected_by_erp = payload.get("reason_code") == "erp_rejected"
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="refused",
                    erp_name=erp_name if rejected_by_erp else "",
                    reason=str(payload.get("reseller_message") or ""),
                )
            )
        elif e.event_type == "OrderRetrying":
            out.append(
                TimelineEvent(
                    id=e.event_id,
                    at=at,
                    kind="waiting",
                    reason=f"Retrying delivery to the ERP (attempt {payload.get('attempt', 1)}).",
                )
            )
        # OrderReadyForDelivery / OrderLineFulfilled / OrderLineInvoiced /
        # OrderLineVendorDateSet: fulfillment facts, not a step of this narrative — the
        # order's own line table already shows them.

    # BE-07: grouped by delivery event_id, not derived by walking the order's own events —
    # ShipmentRecorded/InvoiceRecorded deliveries have no matching entry in this order's
    # event stream at all, and walking events would silently drop their failures.
    for group in _group_by_event_id(deliveries).values():
        first = group[0]
        snapshot = first.payload.get("order") if isinstance(first.payload, dict) else None
        status = (
            _ui_status(str(snapshot.get("status") or "")) if isinstance(snapshot, dict) else None
        )
        out.append(
            TimelineEvent(
                id=f"upd-{first.event_id}",
                at=first.occurred_at.isoformat(),
                kind="update_sent",
                status=status,
                deliveries=[
                    DeliveryEvent(
                        endpoint_id=str(d.endpoint_id),
                        endpoint=_short_endpoint_url(endpoint_urls.get(str(d.endpoint_id), "")),
                        state="delivered" if d.status is DeliveryStatus.DELIVERED else "failed",
                        at=d.occurred_at.isoformat(),
                        attempts=d.attempts,
                        http_status=_http_status(d.last_response),
                    )
                    for d in group
                ],
            )
        )

    out.sort(key=lambda ev: ev.at)
    return out
