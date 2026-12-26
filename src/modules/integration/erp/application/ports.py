"""Ports for the integration module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from src.shared.types import ErpInstanceId, OrderId


class UnknownErpType(Exception):
    """No adapter is registered for this erp_type (see `infrastructure/registry.py`).
    A configuration gap, not a transient failure — callers should let this surface (e.g.
    to a DLQ for operator triage) rather than retry indefinitely without a code change."""


@dataclass(frozen=True)
class ErpTarget:
    """Resolved erp_instance details handed to an adapter (secret already fetched).

    `credentials` is a generic, per-adapter-interpreted bag of non-secret erp_instance
    parameters (Odoo: `{"database", "username"}`; a token-auth ERP might need an account
    id, or nothing here at all). `secret` stays its own field, resolved via Secrets
    Manager — never put in `credentials`.

    `erp_instance_id` is the connection this target was resolved for — `None` for a target
    built outside a real erp_instance (a connection-health probe, most tests). `ConfigEngine
    Adapter.submit` reads it to resolve that connection's own live field-mapping document
    (BE-17); `None` just means "no connection override", same as before this field existed.
    """

    erp_type: str
    base_url: str
    credentials: dict[str, str]
    secret: str
    erp_instance_id: str | None = None
    # BE-18: this connection's own override (`ErpInstance.timeout_seconds`), `None` meaning
    # "use the adapter's configured default" — see `ConfigEngineAdapter._effective_timeout`.
    timeout_seconds: float | None = None


@dataclass(frozen=True)
class ErpShipmentLine:
    product_key: str
    quantity: str  # decimal as text, same shape the shipment event already carries


@dataclass(frozen=True)
class ErpShipment:
    """One done delivery in the ERP. `erp_shipment_id` is the ERP's own id, stable across polls."""

    erp_shipment_id: str
    lines: tuple[ErpShipmentLine, ...]
    carrier: str | None = None
    tracking_number: str | None = None
    proof_of_delivery: str | None = None


@dataclass(frozen=True)
class ErpInvoice:
    """One posted customer invoice in the ERP. `erp_invoice_id` is stable across polls."""

    erp_invoice_id: str
    lines: tuple[ErpShipmentLine, ...]
    number: str | None = None


@dataclass(frozen=True)
class ErpPartnerOrderLine:
    product_key: str
    quantity: str
    unit_price: str = ""
    currency: str = "USD"


@dataclass(frozen=True)
class ErpPartnerOrder:
    """A sales order that already exists in the ERP. `erp_order_id` is its document name.

    `client_reference_is_erp_native` is True when `client_reference` is not the
    reseller's own PO number but a stand-in the adapter fell back to (the ERP's own
    order id, or its own document number) because no reseller reference field was set
    (or, for SAP, exists at all) — BE-04."""

    erp_order_id: str
    client_reference: str
    lines: tuple[ErpPartnerOrderLine, ...]
    erp_company_id: str = ""
    client_reference_is_erp_native: bool = False


@dataclass(frozen=True)
class SubmissionResult:
    success: bool
    erp_order_id: str | None = None
    error: str | None = None
    terminal: bool = False  # True = permanent failure (do not retry)
    # BE-12: True only for a transport/HTTP-classified failure (unreachable ERP, rejected
    # auth, a 4xx/5xx the profile's own `errors` rules classified) — never for a rejected
    # order (a bad SKU, a missing required field): that's a problem with this order, not
    # with the connection, and must not flip the connection's health to "unreachable".
    connection_problem: bool = False
    # BE-07: the business body actually submitted (JSON text, secret-free) and the
    # ERP-native item code resolved per platform line_id — None/empty on the idempotent
    # "order already exists" path, where nothing was actually submitted.
    request_body: str | None = None
    line_item_codes: dict[str, str] | None = None


# The vocabulary a capability can name — not enforced (no gating logic reads this yet,
# ADR-0015), just a declared, inspectable contract instead of implicit per-adapter code.
KNOWN_CAPABILITIES = frozenset(
    {"tax", "uom", "idempotency", "fail_closed_product", "multi_currency", "partial_fulfillment"}
)


class ErpAdapter(Protocol):
    # Declared, not yet consumed for behavioral gating (ADR-0015) — `DeliveryHandler`
    # logs it so a capability gap is visible, but still calls `submit` the same way for
    # every adapter; real gating is deferred until a second adapter actually needs to
    # differ, so the axes aren't guessed from a sample size of one.
    capabilities: frozenset[str]

    def submit(self, target: ErpTarget, order_payload: dict[str, Any]) -> SubmissionResult: ...
    def fetch_status(self, target: ErpTarget, erp_order_id: str) -> dict[str, str] | None: ...
    def fetch_partner_orders(self, target: ErpTarget, partner_id: str) -> list[ErpPartnerOrder]: ...
    def fetch_shipments(self, target: ErpTarget, erp_order_id: str) -> list[ErpShipment]: ...
    def fetch_invoices(self, target: ErpTarget, erp_order_id: str) -> list[ErpInvoice]: ...
    def cancel(self, target: ErpTarget, erp_order_id: str) -> SubmissionResult: ...


class ValueDivergenceSink(Protocol):
    """Told when an ERP order's current values should be compared against the platform's
    canonical order, so a value-mismatch conflict can be opened (ADR-0027 step 2). Optional on
    the reconcile sweeper — without one, values are not reconciled."""

    def check(self, order_id: str, erp_order: ErpPartnerOrder) -> None: ...


class ErpInstanceResolver(Protocol):
    """Resolves a erp_instance id to a ready-to-use target (base_url + resolved secret)."""

    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None: ...


class OrderReader(Protocol):
    """Reads the ERP-neutral order payload needed to build the ERP request."""

    def read_payload(self, order_id: OrderId) -> dict[str, Any] | None: ...
    def read_retry_attempt(self, order_id: OrderId) -> int:
        """BE-28: this order's current retry count, straight off the aggregate (always
        current — never the eventually-consistent projection) — the delivery handler reads
        this only when a live `RetryPolicySpec` exists, to know which schedule slot its
        NEXT attempt falls into."""
        ...


class OrderCommandPort(Protocol):
    """Narrow command surface the delivery handler uses to drive the order aggregate."""

    def send_to_erp(
        self,
        order_id: OrderId,
        erp_order_id: str,
        request_body: str = "",
        line_item_codes: dict[str, str] | None = None,
    ) -> None: ...
    def reject(self, order_id: OrderId, reason_code: str, message: str) -> None: ...
    def mark_retrying(self, order_id: OrderId, attempt: int, next_retry_at: str) -> None: ...
