"""Composition root — the one place the object graph is wired.

Bridges modules to each other's ports (bindings, erp_instance resolution) and selects
infrastructure by `settings.profile`:
- "memory": in-memory bus + event store, for local dev/tests (no infra),
- "postgres": PostgresEventStore + Postgres repos/projection store + real/stub Odoo
  adapter + Key Vault. The repo publishes nothing itself (PostgresEventStore writes
  the outbox row in the same transaction as the event); the outbox relay and Service Bus consumers
  (worker, item C) do the async delivery. `order_processor` / `delivery_handler` /
  `order_projector` are exposed on the container so the worker can wire the same handler
  instances into `ServiceBusConsumerRunner`s without re-deriving the object graph.

Kept out of the domain: this module is allowed to import everything; nothing imports it
except the api/worker hosts.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from src.modules.integration.conflicts.application.service import ConflictService
from src.modules.integration.conflicts.domain.models import ConflictNotFound, Resolution
from src.modules.integration.conflicts.domain.value_compare import compare_order_values
from src.modules.integration.conflicts.infrastructure.llm_classifier import (
    LlmCauseClassifier,
    UnavailableCauseClassifier,
)
from src.modules.integration.conflicts.infrastructure.llm_explainer import (
    LlmConflictExplainer,
    UnavailableConflictExplainer,
)
from src.modules.integration.conflicts.infrastructure.memory import (
    InMemoryConflictRepository,
    InMemorySeverityRules,
)
from src.modules.integration.conflicts.infrastructure.postgres import (
    PostgresConflictRepository,
    PostgresSeverityRuleRepository,
)
from src.modules.integration.deadletters.application.service import DeadLetterService
from src.modules.integration.deadletters.infrastructure.investigator import (
    LlmExceptionInvestigator,
    UnavailableExceptionInvestigator,
)
from src.modules.integration.deadletters.infrastructure.llm_clusterer import (
    LlmDeadLetterClusterer,
    UnavailableDeadLetterClusterer,
)
from src.modules.integration.deadletters.infrastructure.memory import (
    InMemoryDeadLetterQueue,
    InMemoryIntegrationHealth,
    InMemoryResendPurgeHistory,
    StubDeadLetterQueue,
    UnavailableIntegrationHealth,
)
from src.modules.integration.deadletters.infrastructure.postgres import (
    PostgresResendPurgeHistory,
)
from src.modules.integration.erp.application.delivery import DeliveryHandler
from src.modules.integration.erp.application.ports import (
    ErpAdapter,
    ErpInvoice,
    ErpPartnerOrder,
    ErpShipment,
    ErpTarget,
    UnknownErpType,
)
from src.modules.integration.erp.application.reconcile import ReconcileSweeper
from src.modules.integration.erp.infrastructure.demo_adapter import DemoRejectingAdapter
from src.modules.integration.erp.infrastructure.registry import build_adapter_registry
from src.modules.integration.erp.infrastructure.stub_adapter import StubErpAdapter
from src.modules.integration.erp.type_document.application.service import TypeDocumentService
from src.modules.integration.erp.type_document.infrastructure.chat_proposer import (
    LlmFieldMappingChatProposer,
)
from src.modules.integration.erp.type_document.infrastructure.connection_override_proposer import (
    LlmConnectionOverrideProposer,
)
from src.modules.integration.erp.type_document.infrastructure.memory import (
    MemoryInstanceOverrideRepository,
    MemoryTypeDocumentRepository,
    StubConnectionOverrideProposer,
    StubFieldMappingChatProposer,
)
from src.modules.integration.erp.type_document.infrastructure.postgres import (
    PostgresInstanceOverrideRepository,
    PostgresTypeDocumentRepository,
)
from src.modules.integration.mapping.application.processing import process_pending_jobs
from src.modules.integration.mapping.application.service import MappingService
from src.modules.integration.mapping.application.suggestion_service import (
    SampleRequestSuggestionService,
)
from src.modules.integration.mapping.infrastructure.agent_launcher import HttpAdapterRunLauncher
from src.modules.integration.mapping.infrastructure.llm_proposer import LlmMappingProposer
from src.modules.integration.mapping.infrastructure.memory import (
    InMemoryCanonicalSchemaRepository,
    InMemoryMappingJobRepository,
    StubAdapterRunLauncher,
    StubMappingProposer,
    StubSampleRequestSuggester,
)
from src.modules.integration.mapping.infrastructure.postgres import (
    PostgresCanonicalSchemaRepository,
    PostgresMappingJobRepository,
)
from src.modules.integration.mapping.infrastructure.request_suggester import (
    LlmSampleRequestSuggester,
)
from src.modules.integration.webhooks_inbound.application.ingress import InboundWebhookService
from src.modules.integration.webhooks_inbound.infrastructure.memory import (
    InMemoryDedupStore,
    InMemoryEventInbox,
    InMemoryOrderLocator,
)
from src.modules.integration.webhooks_inbound.infrastructure.postgres import (
    PostgresDedupStore,
    PostgresEventInbox,
    PostgresOrderLocator,
)
from src.modules.integration.webhooks_outbound.application.dispatch import WebhookDispatchService
from src.modules.integration.webhooks_outbound.domain.models import DISPATCHABLE_EVENT_TYPES
from src.modules.integration.webhooks_outbound.infrastructure.http_sender import HttpWebhookSender
from src.modules.integration.webhooks_outbound.infrastructure.memory import (
    InMemoryWebhookDeliveryRepository,
    InMemoryWebhookEndpointRepository,
)
from src.modules.integration.webhooks_outbound.infrastructure.postgres import (
    PostgresWebhookDeliveryRepository,
    PostgresWebhookEndpointRepository,
)
from src.modules.reference.approvals.application.service import ApprovalService
from src.modules.reference.approvals.infrastructure.memory import MemoryApprovalRepository
from src.modules.reference.approvals.infrastructure.postgres import PostgresApprovalRepository
from src.modules.reference.connection_drafts.infrastructure.memory import (
    InMemoryConnectionDraftRepository,
)
from src.modules.reference.connection_drafts.infrastructure.postgres import (
    PostgresConnectionDraftRepository,
)
from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.erp_instances.infrastructure.memory import InMemoryErpInstanceRepository
from src.modules.reference.erp_instances.infrastructure.postgres import (
    PostgresErpInstanceRepository,
)
from src.modules.reference.signin_invites.infrastructure.memory import (
    InMemorySignInInviteRepository,
)
from src.modules.reference.signin_invites.infrastructure.postgres import (
    PostgresSignInInviteRepository,
)
from src.modules.reference.tenancy.application.service import BindingService
from src.modules.reference.tenancy.infrastructure.memory import (
    InMemoryBindingRepository,
    InMemoryResellerRepository,
)
from src.modules.reference.tenancy.infrastructure.postgres import (
    PostgresBindingRepository,
    PostgresResellerRepository,
)
from src.modules.sales.invoicing.application.service import InvoiceService
from src.modules.sales.invoicing.domain.aggregate import Invoice
from src.modules.sales.ordering.application.adapters import (
    OrderCommandAdapter,
    OrderReaderAdapter,
    StatusApplier,
)
from src.modules.sales.ordering.application.fulfillment_consumer import OrderFulfillmentConsumer
from src.modules.sales.ordering.application.order_service import OrderService
from src.modules.sales.ordering.application.processing import OrderProcessor
from src.modules.sales.ordering.domain.aggregate import Order
from src.modules.sales.ordering.domain.models import OrderLine
from src.modules.sales.ordering.projections.postgres_store import PostgresOrderProjectionStore
from src.modules.sales.ordering.projections.projector import OrderProjector
from src.modules.sales.ordering.projections.store import OrderProjectionStore
from src.modules.sales.quoting.application.po_extraction_service import POExtractionService
from src.modules.sales.quoting.application.service import QuoteService
from src.modules.sales.quoting.domain.errors import PriceNotQuoted
from src.modules.sales.quoting.infrastructure.memory import (
    InMemoryQuoteRepository,
    InMemorySubsidiaryRepository,
    InMemorySubsidiaryRouteRepository,
)
from src.modules.sales.quoting.infrastructure.postgres import (
    PostgresQuoteRepository,
    PostgresSubsidiaryRepository,
    PostgresSubsidiaryRouteRepository,
)
from src.modules.sales.shipment.application.service import ShipmentService
from src.modules.sales.shipment.domain.aggregate import Shipment
from src.shared.config import Settings, get_settings
from src.shared.email.client import EmailSender, NullEmailSender, SmtpEmailSender
from src.shared.erp_probe import ErpProbe, GenericErpProbe, ProbeSample, StubErpProbe
from src.shared.eventsourcing import EventSourcedRepository, EventStore, InMemoryEventStore
from src.shared.identity import (
    EntraIdentityProvider,
    HeaderStubIdentityProvider,
    IdentityProvider,
    KeycloakAdminClient,
    KeycloakIdentityProvider,
)
from src.shared.llm import (
    AnthropicLlmClient,
    AzureFoundryLlmClient,
    BedrockLlmClient,
    DocumentLlmClient,
    OpenAiLlmClient,
)
from src.shared.messaging import InMemoryMessageBus
from src.shared.messaging.dead_letter_queue_azure import AzureServiceBusDeadLetterQueue
from src.shared.messaging.facts import BusFactPublisher, FactPublisher, OutboxFactPublisher
from src.shared.monitoring.azure import AzureMonitorIntegrationHealth
from src.shared.persistence.engine import get_session_factory
from src.shared.persistence.event_store import PostgresEventStore
from src.shared.secrets import EnvSecretStore, SecretNotFound, SecretStore
from src.shared.secrets.azure import KeyVaultSecretStore
from src.shared.types import ErpInstanceId, OrderId, TenantId, generate_id

if TYPE_CHECKING:
    from collections.abc import Callable

    from src.modules.integration.conflicts.application.ports import (
        CauseClassifier,
        ConflictExplainer,
    )
    from src.modules.integration.deadletters.application.ports import (
        DeadLetterClusterer,
        DeadLetterQueue,
        ExceptionInvestigator,
        IntegrationHealth,
    )
    from src.modules.integration.erp.type_document.application.ports import (
        ConnectionOverrideProposer,
        FieldMappingChatProposer,
    )
    from src.modules.integration.mapping.application.ports import (
        LlmClient,
        MappingJobRepository,
        MappingProposer,
    )
    from src.modules.integration.webhooks_outbound.application.ports import (
        WebhookDeliveryRepository,
        WebhookEndpointRepository,
    )
    from src.modules.reference.approvals.domain.models import ApprovalRequest
    from src.modules.reference.connection_drafts.application.ports import (
        ConnectionDraftRepository,
    )
    from src.modules.reference.erp_instances.application.ports import (
        ErpInstanceRepository,
        NativeConnectionProbe,
    )
    from src.modules.reference.signin_invites.application.ports import SignInInviteRepository
    from src.modules.reference.tenancy.application.ports import (
        BindingRepository,
        ResellerRepository,
    )
    from src.modules.sales.quoting.application.ports import (
        QuoteRepository,
        SubsidiaryRepository,
        SubsidiaryRouteRepository,
    )


log = logging.getLogger(__name__)


# --- bridge adapters: other modules' repos -> the ports ordering/integration expect ---
def _memory_erp_adapter(
    settings: Settings, type_document_service: TypeDocumentService | None = None
) -> Callable[[str], ErpAdapter]:
    """The memory profile's ERP dispatch. `erp_adapter_mode="stub"` (tests, and anything
    with no live ERP to call) keeps the deterministic in-memory stub — with
    DEMO_REJECT_ERP_CUSTOMERS also set, the listed customers' orders are rejected so
    conflicts appear without a real ERP. Otherwise (the default, same as the postgres
    profile) every ERP type dispatches to its real adapter via the same registry —
    point a erp_instance's base_url at a mock server or a real account and nothing else
    changes."""
    if settings.erp_adapter_mode == "stub":
        stub = StubErpAdapter()
        demo_adapter: ErpAdapter = (
            DemoRejectingAdapter(stub, settings.demo_reject_erp_customers)
            if settings.demo_reject_erp_customers
            else stub
        )
        return lambda _erp_type: demo_adapter
    return _resolve_adapter_for(settings, type_document_service)


def _conflict_explainer(settings: Settings, secrets: SecretStore) -> ConflictExplainer:
    """AI summaries use the configured LLM provider. With none configured, the drawer says the
    summary is unavailable. The client is only built when a summary is first asked for."""
    if not (settings.llm_provider or settings.mapping_llm_provider):
        return UnavailableConflictExplainer()
    return LlmConflictExplainer(lambda: _llm_client(settings, secrets))


def _cause_classifier(settings: Settings, secrets: SecretStore) -> CauseClassifier:
    """Same provider rule as the summaries: none configured means no suggestions, not an error."""
    if not (settings.llm_provider or settings.mapping_llm_provider):
        return UnavailableCauseClassifier()
    return LlmCauseClassifier(lambda: _llm_client(settings, secrets))


def _dead_letter_clusterer(settings: Settings, secrets: SecretStore) -> DeadLetterClusterer:
    """Same provider rule as the other AI features: none configured falls back to the
    rule-based clusterer, not an error - unlike the conflict summaries, clustering always
    has a legitimate non-AI answer."""
    if not (settings.llm_provider or settings.mapping_llm_provider):
        return UnavailableDeadLetterClusterer()
    return LlmDeadLetterClusterer(lambda: _llm_client(settings, secrets))


def _integration_health(
    settings: Settings, demo_queue: InMemoryDeadLetterQueue | None
) -> IntegrationHealth:
    """A real workspace always wins. Otherwise, the memory profile derives a demo signal
    from its own seeded dead letters (`demo_queue`); the postgres profile without a
    workspace configured reports no signal at all - an empty list, not an error."""
    if settings.azure_log_analytics_workspace_id:
        return AzureMonitorIntegrationHealth(
            settings.azure_log_analytics_workspace_id,
            managed_identity_client_id=settings.azure_managed_identity_client_id,
        )
    if demo_queue is not None:
        return InMemoryIntegrationHealth(demo_queue)
    return UnavailableIntegrationHealth()


def _exception_investigator(settings: Settings, secrets: SecretStore) -> ExceptionInvestigator:
    """Same provider rule as the other AI features - but unlike clustering, there's no
    non-AI answer to "explain this", so none configured is a real unavailable case."""
    if not (settings.llm_provider or settings.mapping_llm_provider):
        return UnavailableExceptionInvestigator()
    return LlmExceptionInvestigator(lambda: _llm_client(settings, secrets))


# Matches infra/azure/locals.tf's subscription_filters keys exactly - the platform's
# fixed topology (one topic, five subscriptions). Duplicated here, same as in the
# dead-letter UI's SOURCE_HINTS and settings.py's worker-role list, because there's no
# single source of truth for this list yet across Terraform and the app.
_DEAD_LETTER_SUBSCRIPTIONS = (
    "order-processing",
    "order-delivery",
    "order-fulfillment",
    "projections",
    "webhook-dispatch",
)


def _dead_letter_queue(settings: Settings) -> DeadLetterQueue:
    """No Service Bus namespace configured (e.g. local postgres testing without the
    full Azure stack) falls back to the stub - never an error, same "incomplete
    config isn't a crash" rule as every other optional adapter here."""
    if not settings.azure_servicebus_namespace:
        return StubDeadLetterQueue()
    return AzureServiceBusDeadLetterQueue(
        settings.azure_servicebus_namespace,
        settings.azure_servicebus_topic,
        _DEAD_LETTER_SUBSCRIPTIONS,
        connection_string=settings.azure_servicebus_connection_string,
        managed_identity_client_id=settings.azure_managed_identity_client_id,
    )


class OrderConflictRecorder:
    """Turns delivery outcomes into operator conflicts. The delivery handler knows the order
    id only, so the tenant is read from the order's projection here."""

    def __init__(
        self,
        conflicts: ConflictService,
        projections: OrderProjectionStore | PostgresOrderProjectionStore,
    ) -> None:
        self._conflicts = conflicts
        self._projections = projections

    def record(self, order_id: OrderId, *, reason_code: str, reason: str, terminal: bool) -> None:
        view = self._projections.get_operator_view(order_id)
        if view is None:
            return
        self._conflicts.record_failure(
            tenant_id=view.tenant_id,
            order_id=str(order_id),
            reason_code=reason_code,
            reason=reason,
            terminal=terminal,
        )

    def cleared(self, order_id: OrderId) -> None:
        self._conflicts.close_for_order(str(order_id))


class StatusDivergenceRecorder:
    """Turns an inbound ERP update that contradicts the order's state (a status a terminal
    order forbids) into an operator conflict (ADR-0026). Implements webhooks_inbound's
    DivergenceSink; the tenant is read from the order's projection, like OrderConflictRecorder."""

    def __init__(
        self,
        conflicts: ConflictService,
        projections: OrderProjectionStore | PostgresOrderProjectionStore,
    ) -> None:
        self._conflicts = conflicts
        self._projections = projections

    def status_rejected(self, order_id: OrderId, attempted_status: str) -> None:
        view = self._projections.get_operator_view(order_id)
        if view is None:
            return
        self._conflicts.note_divergence(
            tenant_id=view.tenant_id,
            order_id=str(order_id),
            reason_code="illegal_status_transition",
            reason=(
                f"The ERP reported status '{attempted_status}', which the order's current "
                "state does not allow (for example an update after it was cancelled or closed)."
            ),
        )


class OverCountRecorder:
    """Opens a conflict when a shipment/invoice pushes a line's cumulative quantity past what
    was ordered (taxonomy #11, ADR-0027). Implements the ordering saga's FulfillmentAnomalySink;
    the tenant is read from the order's projection, like the recorders above."""

    def __init__(
        self,
        conflicts: ConflictService,
        projections: OrderProjectionStore | PostgresOrderProjectionStore,
    ) -> None:
        self._conflicts = conflicts
        self._projections = projections

    def over_counted(self, order_id: str, lines: list[tuple[str, str, str, str]]) -> None:
        view = self._projections.get_operator_view(OrderId(order_id))
        if view is None:
            return
        detail = "; ".join(
            f"{line} {kind} {counted} of {ordered} ordered"
            for line, kind, ordered, counted in lines
        )
        self._conflicts.note_divergence(
            tenant_id=view.tenant_id,
            order_id=order_id,
            reason_code="over_fulfilled",
            reason=f"A cumulative quantity exceeds the ordered quantity: {detail}.",
        )


class ValueConflictRecorder:
    """Compares an ERP order's current values against the platform's canonical order and opens a
    value-mismatch conflict for any differing field (ADR-0027 step 2). Implements the reconcile
    sweeper's ValueDivergenceSink; canonical lines come from the OrderReader, tenant from the
    projection."""

    def __init__(
        self,
        conflicts: ConflictService,
        projections: OrderProjectionStore | PostgresOrderProjectionStore,
        order_reader: OrderReaderAdapter,
    ) -> None:
        self._conflicts = conflicts
        self._projections = projections
        self._order_reader = order_reader

    def check(self, order_id: str, erp_order: ErpPartnerOrder) -> None:
        view = self._projections.get_operator_view(OrderId(order_id))
        if view is None:
            return
        canonical = self._order_reader.read_payload(OrderId(order_id))
        if canonical is None:
            return
        erp_lines = [
            {
                "product_key": line.product_key,
                "quantity": line.quantity,
                "unit_price": line.unit_price,
            }
            for line in erp_order.lines
        ]
        diffs = compare_order_values(canonical.get("lines", []), erp_lines)
        if diffs:
            self._conflicts.note_value_conflict(
                tenant_id=view.tenant_id, order_id=order_id, fields=diffs
            )


class QuoteOrderIntake:
    """The reseller's side of ADR-0002/FR-B: places a new order against an already-issued
    quote, each line priced from that quote (never the caller's own number — a reseller
    could otherwise name its own price). Ordering and quoting stay decoupled (ordering
    takes plain lines, quoting knows nothing about orders); this is the glue, same role as
    the conflict recorders above."""

    def __init__(self, order_service: OrderService, quote_service: QuoteService) -> None:
        self._orders = order_service
        self._quotes = quote_service

    def submit(
        self, *, quote_id: str, client_reference: str, lines: list[tuple[str, Decimal]]
    ) -> OrderId:
        quote = self._quotes.require_valid_quote(quote_id, on=date.today())
        order_lines: list[OrderLine] = []
        for index, (product_key, quantity) in enumerate(lines, start=1):
            quoted = quote.find_line(product_key)
            if quoted is None:
                raise PriceNotQuoted(product_key)
            order_lines.append(
                OrderLine(
                    product_key=product_key,
                    quantity=quantity,
                    unit_of_measure=quoted.unit_of_measure,
                    line_id=f"{quote_id}_{index}",
                    kind=quoted.kind,
                    unit_price=quoted.unit_price,
                )
            )
        order_id = self._orders.submit_order(
            tenant_id=quote.tenant_id,
            client_reference=client_reference,
            lines=order_lines,
            quote_id=quote.quote_id,
            subsidiary_id=quote.subsidiary_id,
            end_customer_name=quote.end_customer.name,
            ship_to=quote.end_customer.ship_to,
            routed_to_erp_instance_id=quote.routed_to_erp_instance_id,
        )
        self._quotes.mark_accepted(quote.quote_id)
        return order_id


class TenancyBindingQuery:
    def __init__(self, bindings: BindingRepository) -> None:
        self._bindings = bindings

    def is_bound(self, tenant_id: TenantId, erp_instance_id: ErpInstanceId) -> bool:
        binding = self._bindings.find_by_tenant_and_erp_instance(tenant_id, erp_instance_id)
        return binding is not None and binding.is_verified


class TenancyCustomerDirectory:
    """Resolves a reseller's ERP customer id for a erp_instance, from the binding — the id
    the order is sent to the ERP as (FR-A1). Operator-only data; stays off reseller views."""

    def __init__(self, bindings: BindingRepository) -> None:
        self._bindings = bindings

    def erp_customer_id_for(
        self, tenant_id: TenantId, erp_instance_id: ErpInstanceId
    ) -> str | None:
        binding = self._bindings.find_by_tenant_and_erp_instance(tenant_id, erp_instance_id)
        return binding.erp_customer_id if binding is not None else None


class ErpInstancesResolver:
    def __init__(self, erp_instances: ErpInstanceRepository, secrets: SecretStore) -> None:
        self._erp_instances = erp_instances
        self._secrets = secrets

    def resolve(self, erp_instance_id: ErpInstanceId) -> ErpTarget | None:
        erp_instance = self._erp_instances.get(erp_instance_id)
        if erp_instance is None or not erp_instance.is_active:
            return None
        return ErpTarget(
            erp_type=erp_instance.erp_type,
            base_url=erp_instance.base_url,
            credentials=dict(erp_instance.credentials),
            secret=self._secrets.get_secret(erp_instance.secret_ref),
            erp_instance_id=str(erp_instance_id),
            timeout_seconds=erp_instance.timeout_seconds,
        )


class ErpInstanceWebhookSecretResolver:
    """Resolves the per-erp_instance inbound-webhook secret — `webhook_secret_ref`, which
    is deliberately NOT the same secret as the ERP login credential (`secret_ref`); see
    `ErpInstance.webhook_secret_ref`. `None` (no secret configured, or resolution
    failed) means this erp_instance hasn't onboarded webhooks yet — every webhook for it
    is rejected UNAUTHORIZED, which is correct: it falls back to the reconcile sweeper."""

    def __init__(self, erp_instances: ErpInstanceRepository, secrets: SecretStore) -> None:
        self._erp_instances = erp_instances
        self._secrets = secrets

    def secret_for(self, erp_instance_id: ErpInstanceId) -> str | None:
        erp_instance = self._erp_instances.get(erp_instance_id)
        if erp_instance is None or erp_instance.webhook_secret_ref is None:
            return None
        try:
            return self._secrets.get_secret(erp_instance.webhook_secret_ref)
        except Exception:
            return None


def _discover_new_orders(
    erp_instance_id: ErpInstanceId,
    *,
    erp_instances_resolver: ErpInstancesResolver,
    adapter_for: Callable[[str], ErpAdapter],
    bindings: BindingRepository,
    quote_service: QuoteService,
    order_service: OrderService,
) -> list[str]:
    """Adopt sales orders that already exist in the ERP for every verified binding on this
    erp_instance — an order a NetSuite/Odoo user entered directly, not one this platform
    pushed out. Shared by both profiles' `ReconcileSweeper.discover` callback: postgres's
    worker calls it on a schedule, the memory profile (no scheduler/worker process) exposes
    it on demand via the `discoverOrders` GraphQL mutation instead."""
    target = erp_instances_resolver.resolve(erp_instance_id)
    if target is None:
        return []
    fetch = getattr(adapter_for(target.erp_type), "fetch_partner_orders", None)
    if fetch is None:
        return []
    ids: list[str] = []
    for binding in bindings.list_all():
        if str(binding.erp_instance_id) != str(erp_instance_id) or not binding.is_verified:
            continue
        try:
            found = fetch(target, binding.erp_customer_id)
        except Exception:
            log.exception(
                "could not list ERP orders erp_instance=%s partner=%s",
                erp_instance_id,
                binding.erp_customer_id,
            )
            continue
        for erp_order in found:
            subsidiary_id = quote_service.find_subsidiary(
                str(erp_instance_id), erp_order.erp_company_id
            )
            if not subsidiary_id:
                log.info(
                    "skip ERP order erp_instance=%s order=%s company=%s: no subsidiary",
                    erp_instance_id,
                    erp_order.erp_order_id,
                    erp_order.erp_company_id,
                )
                continue
            adopted = order_service.observe_erp_order(
                tenant_id=binding.tenant_id,
                erp_instance_id=str(erp_instance_id),
                erp_order_id=erp_order.erp_order_id,
                client_reference=erp_order.client_reference,
                lines=erp_order.lines,
                subsidiary_id=subsidiary_id,
                client_reference_is_erp_native=erp_order.client_reference_is_erp_native,
            )
            if adopted is not None:
                ids.append(erp_order.erp_order_id)
    return ids


@dataclass
class Container:
    settings: Settings
    order_service: OrderService
    projections: OrderProjectionStore | PostgresOrderProjectionStore
    ingress: InboundWebhookService
    bus: InMemoryMessageBus | None  # None in the postgres profile (no synchronous bus)
    drain: Callable[[], None]  # memory: bus.run_until_empty; postgres: no-op, worker drains
    erp_instances: ErpInstanceRepository
    # BE-05: the Connect wizard's own server-side draft state (one row per in-progress
    # setup) — never read/written by anything outside the `connectionDraft*`/
    # `createConnectionFromDraft` GraphQL surface.
    connection_drafts: ConnectionDraftRepository
    bindings: BindingRepository
    resellers: ResellerRepository
    order_processor: OrderProcessor
    delivery_handler: DeliveryHandler
    order_projector: OrderProjector
    reconcile_sweeper: ReconcileSweeper | None  # built in both profiles now
    identity: IdentityProvider
    event_store: (
        EventStore  # raw event access — the operator "order events" dev view reads this directly
    )
    webhook_endpoints: WebhookEndpointRepository
    webhook_deliveries: WebhookDeliveryRepository
    webhook_dispatcher: WebhookDispatchService
    # exposed so WebhookEndpointService (GraphQL layer) can generate+store signing secrets
    secrets: SecretStore
    # the ERP probe used both by MappingService (onboarding sample fetch) and by
    # ErpInstanceService's "test endpoint" action (GraphQL layer) — stub offline, generic
    # (stdlib HTTP) in postgres
    erp_probe: ErpProbe
    # Real per-request signing for the ERP types whose auth the generic `erp_probe` above
    # can't produce (NetSuite's OAuth1) — `None` means "none for this erp_type, use the
    # generic probe". See `NativeConnectionProbe` (erp_instances/application/ports.py).
    native_erp_probe: NativeConnectionProbe | None
    # catalog/erp_instances/tenancy publish notifications through this
    # (src/shared/messaging/facts.py)
    facts: FactPublisher
    shipment_service: ShipmentService
    invoice_service: InvoiceService
    # ordering side of the shipment/invoice saga (ADR-0018) — the `order-fulfillment`
    # consumer; exposed so the worker can wire it into a ServiceBusConsumerRunner
    order_fulfillment_consumer: OrderFulfillmentConsumer
    orders: EventSourcedRepository[
        Order
    ]  # exposed so GraphQL can read fulfillment_status/invoice_status (derived, aggregate-only)
    quote_service: QuoteService
    quote_order_intake: QuoteOrderIntake
    quotes: QuoteRepository
    # BE-14: reseller-facing email (quote-out, status-out) and the PO-in extraction
    # draft. An unconfigured document LLM provider surfaces as a clear error on the one
    # `extractPurchaseOrder` call that needs it (lazy client construction), not a
    # startup crash — same shape as this codebase's other LLM-backed services.
    email_sender: EmailSender
    po_extraction: POExtractionService
    subsidiaries: SubsidiaryRepository
    subsidiary_routes: SubsidiaryRouteRepository
    # ERP field-mapping proposer (operator AdminOps "ERP mapping" tab). `mapping_jobs` and
    # `mapping_proposer` are exposed so the worker's `mapping` role can run the LLM off the
    # request path; `mapping_process_pending` processes inline in the memory profile (with
    # a deterministic stub proposer) and is a no-op in postgres (the worker does it).
    mapping_service: MappingService
    mapping_jobs: MappingJobRepository
    # BE-08: the versioned, approvable Field Mapping / Status Rules / Error Handling
    # document per erp_type, plus per-erp_instance overrides — a separate, newer concept
    # from `mapping_service` above (that one is the one-shot onboarding proposer for an
    # erp_type with no adapter yet; this one edits the document for a type the engine
    # already drives, and does not (yet) feed back into live delivery — see the BE-08
    # report).
    type_document_service: TypeDocumentService
    # BE-01: the generic pending/approve/reject primitive. `approvals.request`'s callers
    # (the GraphQL layer) own which `kind`s exist and what their payload means; the
    # kind -> applier wiring (what actually happens on approve) lives below, in each
    # profile builder, so this module never imports type_document/quoting.
    approvals: ApprovalService
    # BE-13: real extraction behind the Field Mapping chat panel — never applies anything
    # itself, only proposes (see `apply_field_change` for the accept step).
    mapping_chat_proposer: FieldMappingChatProposer
    # BE-02: same real-extraction bar, for one connection's own field overrides — never
    # applies anything itself either (see `apply_instance_field_override`).
    connection_override_proposer: ConnectionOverrideProposer
    # Order conflicts: failed or rejected deliveries awaiting an operator.
    conflicts: ConflictService
    conflict_explainer: ConflictExplainer
    # Dead letters live in Service Bus itself (not here) - read on demand, clustered, and
    # acted on (resend/purge).
    dead_letters: DeadLetterService
    mapping_proposer: MappingProposer
    mapping_process_pending: Callable[[], int]
    # Suggests which record kinds/paths to pull live during onboarding (separate from
    # mapping_proposer — a different, synchronous LLM call, answered straight from the
    # request path since it's cheap, not handed to the worker).
    sample_request_suggestion: SampleRequestSuggestionService
    # ADR-0021's derived `hasAdapter` fact — read by the GraphQL layer per-erp_instance and
    # by MappingService's per-erp_type dedupe guard (ADR-0022); never stored.
    has_adapter: Callable[[str], bool]
    # Exposed so the GraphQL layer can call `reconcile_sweeper` / `_discover_new_orders`
    # on demand (the `discoverOrders` mutation) — everywhere else it's used internally,
    # built once per profile in this module.
    adapter_for: Callable[[str], ErpAdapter]
    # Backs the User Settings page (list/add/remove back-office users, set their role).
    # None when KEYCLOAK_ADMIN_CLIENT_SECRET isn't set - the page shows "unavailable"
    # rather than crash, same pattern as the LLM clients.
    user_admin: KeycloakAdminClient | None
    # BE-19: time-limited, single-use sign-in invite tokens. A repository, not a built
    # `SignInInviteService` - the GraphQL/HTTP layers build one per call the same
    # economical way they already build `ErpInstanceService`, since the service itself
    # holds no state beyond this repository and `email_sender`/`settings`.
    signin_invites: SignInInviteRepository


def _matched_lines(
    order: Order, items: list, already_allocated: dict[str, Decimal]
) -> list[dict[str, str]]:
    """Map an ERP document's SKUs onto this order's line ids, splitting one item's
    quantity across order lines in line order when more than one line shares a
    product_key (e.g. a backorder split into two lines of the same SKU - nothing
    enforces one line per product_key, see order_service.py's `line_id=f"{order_id}_
    {index}"`). Matching by product_key alone and always taking the first such line (the
    previous behavior) silently misattributed every later line's shipped/invoiced
    quantity onto the first one instead - confirmed as a real risk, not hypothetical, by
    a repo-wide audit for this bug shape. `already_allocated` (the order's own
    `shipped_qty_by_line`/`invoiced_qty_by_line`, matching which sync is calling this)
    accounts for quantity a *previous* ERP document already placed on a line, so a line
    already full is skipped here too, not just within one call. An unknown SKU is
    skipped; quantity left over once every matching line's own ordered quantity is
    exhausted lands on the last line rather than being dropped."""
    queues: dict[str, list[list[Any]]] = {}
    for line in order.lines:
        remaining = line.quantity - already_allocated.get(line.line_id, Decimal(0))
        if remaining > 0:
            queues.setdefault(line.product_key, []).append([line.line_id, remaining])

    matched: list[dict[str, str]] = []
    for item in items:
        queue = queues.get(item.product_key)
        if not queue:
            continue
        remaining_qty = Decimal(item.quantity)
        while queue and remaining_qty > 0:
            line_id, capacity = queue[0]
            take = min(remaining_qty, capacity) if len(queue) > 1 else remaining_qty
            matched.append({"line_id": line_id, "quantity": str(take)})
            remaining_qty -= take
            capacity -= take
            if capacity <= 0 or len(queue) == 1:
                queue.pop(0)
            else:
                queue[0][1] = capacity
    return matched


def _erp_shipment_sync(orders: EventSourcedRepository[Order], shipments: ShipmentService):
    """Turn ERP deliveries into shipment records. A repeat poll of the same picking is a no-op."""

    def sync(order_id: str, erp_shipments: list[ErpShipment]) -> None:
        order = orders.get(order_id)
        # Starts from the order's own persisted total, then grows across this loop -
        # order.shipped_qty_by_line only reflects shipments already applied to the
        # aggregate (ADR-0018's async saga), so without this running copy, two
        # erp_shipments landing in the same poll and sharing a product_key with more
        # than one order line would each see the line as fully available.
        allocated_so_far = dict(order.shipped_qty_by_line)
        for erp_shipment in erp_shipments:
            lines = _matched_lines(order, list(erp_shipment.lines), allocated_so_far)
            if not lines:
                continue
            for matched in lines:
                allocated_so_far[matched["line_id"]] = allocated_so_far.get(
                    matched["line_id"], Decimal(0)
                ) + Decimal(matched["quantity"])
            shipments.record_once(
                shipment_id=f"shp_{erp_shipment.erp_shipment_id}",
                order_id=order_id,
                lines=lines,
                carrier=erp_shipment.carrier,
                tracking_number=erp_shipment.tracking_number,
                proof_of_delivery=erp_shipment.proof_of_delivery,
                tenant_id=str(order.tenant_id),
            )

    return sync


def _webhook_refresh(erp_instances, adapter_for, sync_shipments, sync_invoices):
    """A webhook names the order. Shipments and invoices are read from the ERP, same as
    the sweep."""

    def refresh(erp_instance_id: ErpInstanceId, erp_order_id: str, order_id: str) -> None:
        target = erp_instances.resolve(erp_instance_id)
        if target is None:
            return
        adapter = adapter_for(target.erp_type)
        sync_shipments(order_id, adapter.fetch_shipments(target, erp_order_id))
        sync_invoices(order_id, adapter.fetch_invoices(target, erp_order_id))

    return refresh


def _erp_invoice_sync(orders: EventSourcedRepository[Order], invoices: InvoiceService):
    """Turn ERP invoices into invoice records. A repeat poll of the same invoice is a no-op."""

    def sync(order_id: str, erp_invoices: list[ErpInvoice]) -> None:
        order = orders.get(order_id)
        # See _erp_shipment_sync's identical comment - same reasoning, invoiced_qty_by_line.
        allocated_so_far = dict(order.invoiced_qty_by_line)
        for erp_invoice in erp_invoices:
            lines = _matched_lines(order, list(erp_invoice.lines), allocated_so_far)
            if not lines:
                continue
            for matched in lines:
                allocated_so_far[matched["line_id"]] = allocated_so_far.get(
                    matched["line_id"], Decimal(0)
                ) + Decimal(matched["quantity"])
            invoices.record_once(
                invoice_id=f"inv_{erp_invoice.erp_invoice_id}",
                order_id=order_id,
                lines=lines,
                erp_invoice_id=erp_invoice.number or erp_invoice.erp_invoice_id,
                tenant_id=str(order.tenant_id),
            )

    return sync


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or get_settings()
    if settings.profile == "postgres":
        return _build_postgres_container(settings)
    return _build_memory_container(settings)


# (tenant, name, ERP customer, PO number base). The customer decides what the demo ERP
# says about its orders (see DEMO_REJECTIONS in the demo adapter). ACME is the one the ERP
# accepts. The PO base makes each reseller's order references look like real sequential
# purchase-order numbers instead of embedding the raw tenant_id.
_DEMO_RESELLERS: tuple[tuple[str, str, str, int], ...] = (
    ("tnt_exn", "EXN", "1", 55012),
    ("tnt_acme", "ACME", "2", 48213),
    ("tnt_bolt", "Bolt Supplies", "3", 91045),
    ("tnt_cora", "Cora Foods", "4", 26780),
    ("tnt_delta", "Delta Tools", "5", 63398),
    ("tnt_ember", "Ember Parts", "6", 17524),
    ("tnt_flint", "Flint Traders", "7", 80236),
)
# Same small industrial-distributor catalog as scripts/seed_demo.py — rotated across
# orders instead of repeating a single placeholder product.
_DEMO_PRODUCT_KEYS: tuple[str, ...] = ("WH-SHLF-500", "PK-WRAP-6CS", "SFT-GLV-12PK", "LED-HB-150W")


def _seed_demo_conflicts(container: Container, repo: EventSourcedRepository[Order]) -> None:
    """Demo data for the conflict queue, written through the same services the app uses. Two
    resellers buy through one Odoo erp_instance. EXN's ERP customer is on the reject list, so its
    orders fail and open conflicts; ACME's are accepted. Runs only when DEMO_REJECT_ERP_CUSTOMERS
    is set, and only in the memory profile."""
    erp_instance = ErpInstanceService(
        container.erp_instances, container.facts, container.secrets, container.erp_probe
    ).register(
        erp_type="ODOO",
        label="Demo Odoo",
        base_url="http://demo-odoo.local:8069",
        credentials={"database": "demo", "username": "admin"},
        secret="demo-only",
    )
    bindings = BindingService(container.bindings, container.facts)
    for tenant_id, name, erp_customer_id, _po_base in _DEMO_RESELLERS:
        container.resellers.upsert(TenantId(tenant_id), name)
        binding = bindings.create_binding(
            tenant_id=TenantId(tenant_id),
            erp_instance_id=erp_instance.erp_instance_id,
            erp_customer_id=erp_customer_id,
        )
        bindings.verify_binding(binding.binding_id)
    for index in range(4):
        product_key = _DEMO_PRODUCT_KEYS[index % len(_DEMO_PRODUCT_KEYS)]
        for tenant_id, _name, _customer, po_base in _DEMO_RESELLERS:
            order = Order.submit(
                order_id=OrderId(generate_id("ord")),
                tenant_id=TenantId(tenant_id),
                client_reference=f"PO-{po_base + index}",
                lines=[
                    OrderLine(
                        product_key=product_key,
                        quantity=Decimal(index + 1),
                        unit_of_measure="each",
                        line_id=generate_id("line"),
                    )
                ],
                routed_to_erp_instance_id=str(erp_instance.erp_instance_id),
            )
            repo.save(order)
    container.drain()


def _approval_appliers(
    type_document_service: TypeDocumentService,
    quote_service: QuoteService,
    conflicts: ConflictService,
) -> dict[str, Callable[[ApprovalRequest], None]]:
    """The approvable kinds BE-01 ships with. A new kind is one more entry here — the
    `approvals` module itself never changes."""

    def apply_erp_type_draft(approved: ApprovalRequest) -> None:
        type_document_service.approve_version(
            approved.subject_id, int(approved.payload["version"]), approved.decided_by
        )

    def apply_connection_override(approved: ApprovalRequest) -> None:
        # BE-21/BE-26: `subject_id` is the `erp_instance_id`; `payload["version"]` is the
        # specific draft version this request was opened for — same shape as
        # `apply_erp_type_draft` above, mirrored onto the instance-level override's own
        # draft/live/retired lifecycle.
        type_document_service.approve_instance_override(
            approved.subject_id, int(approved.payload["version"]), approved.decided_by
        )

    def apply_subsidiary_move(approved: ApprovalRequest) -> None:
        quote_service.set_erp_route(
            approved.subject_id,
            approved.payload["erp_instance_id"],
            approved.payload.get("erp_company_id", ""),
        )

    def apply_conflict_resolution(approved: ApprovalRequest) -> None:
        # BE-06: `subject_id` is the comma-joined conflict ids (readable, and supersedes
        # a still-pending request for the exact same set) — the ids themselves, the only
        # thing ever sent back on approve/reject, live in `payload`. Skips a conflict
        # that's gone or already closed since the request was opened, rather than
        # raising: a raising applier leaves the whole request PENDING forever
        # (`ApprovalService.approve`), which would wedge every other id in it after a
        # partial apply.
        resolution = Resolution(approved.payload["resolution"])
        note = approved.payload.get("note", "")
        for conflict_id in json.loads(approved.payload.get("conflict_ids", "[]")):
            try:
                conflict = conflicts.get(conflict_id)
            except ConflictNotFound:
                continue
            if not conflicts.is_open(conflict):
                continue
            conflicts.resolve(
                conflict_id, resolution=resolution, note=note, performed_by=approved.decided_by
            )

    return {
        "erp_type_draft": apply_erp_type_draft,
        "subsidiary_move": apply_subsidiary_move,
        "conflict_resolution": apply_conflict_resolution,
        "connection_override": apply_connection_override,
    }


def _build_memory_container(settings: Settings) -> Container:
    event_store = InMemoryEventStore()
    bus = InMemoryMessageBus()
    repo: EventSourcedRepository[Order] = EventSourcedRepository(event_store, Order, publisher=bus)
    # Same event store as Order — one `events` table in Postgres too, differentiated by
    # aggregate_type + stream_id, not a separate store per aggregate type.
    # Shipment/Invoice publish their events to the bus (ADR-0018); the ordering saga
    # consumer below reacts to them and bumps the order's quantity scores — no shared
    # write transaction.
    shipment_service = ShipmentService(EventSourcedRepository(event_store, Shipment, publisher=bus))
    invoice_service = InvoiceService(EventSourcedRepository(event_store, Invoice, publisher=bus))

    erp_instances = InMemoryErpInstanceRepository()
    connection_drafts = InMemoryConnectionDraftRepository()
    bindings = InMemoryBindingRepository()
    resellers = InMemoryResellerRepository()
    quotes = InMemoryQuoteRepository()
    subsidiaries = InMemorySubsidiaryRepository()
    subsidiary_routes = InMemorySubsidiaryRouteRepository()
    quote_service = QuoteService(quotes, subsidiaries, subsidiary_routes, resellers)
    secrets: SecretStore = EnvSecretStore()
    email_sender = _email_sender(settings)
    po_extraction = POExtractionService(
        quote_service, lambda: _document_llm_client(settings, secrets)
    )
    # BE-12: lets `delivery`/`reconcile_sweeper` (below) push a real `sending`/`reading`
    # check outcome after every real submit/status read. `StubErpProbe` is fine here even
    # in "real" mode — `record_check` never calls the probe, only `run_checks` does, and
    # that's reached through a fresh `ErpInstanceService` built per GraphQL request instead.
    erp_instances_checks = ErpInstanceService(
        erp_instances, BusFactPublisher(bus), secrets, StubErpProbe()
    )

    projections = OrderProjectionStore()
    locator = InMemoryOrderLocator()

    type_document_service = TypeDocumentService(
        MemoryTypeDocumentRepository(),
        MemoryInstanceOverrideRepository(),
        secret_ref_lookup=_secret_refs_for_erp_type(erp_instances),
    )
    adapter_for = _memory_erp_adapter(settings, type_document_service)
    mapping_chat_proposer: FieldMappingChatProposer = (
        LlmFieldMappingChatProposer(lambda: _llm_client(settings, secrets))
        if _any_llm_provider_configured(settings)
        else StubFieldMappingChatProposer()
    )
    connection_override_proposer: ConnectionOverrideProposer = (
        LlmConnectionOverrideProposer(lambda: _llm_client(settings, secrets))
        if _any_llm_provider_configured(settings)
        else StubConnectionOverrideProposer()
    )
    conflicts = ConflictService(
        InMemoryConflictRepository(),
        rules=InMemorySeverityRules(),
        classifier=_cause_classifier(settings, secrets),
    )
    approvals = ApprovalService(
        MemoryApprovalRepository(),
        _approval_appliers(type_document_service, quote_service, conflicts),
    )

    processor = OrderProcessor(repo, TenancyBindingQuery(bindings))
    order_fulfillment_consumer = OrderFulfillmentConsumer(
        repo, anomalies=OverCountRecorder(conflicts, projections)
    )
    dead_letter_queue = InMemoryDeadLetterQueue()
    if settings.demo_seed_dead_letters:
        dead_letter_queue.seed_demo()
    dead_letters = DeadLetterService(
        dead_letter_queue,
        InMemoryResendPurgeHistory(),
        ai_clusterer=_dead_letter_clusterer(settings, secrets),
        health=_integration_health(settings, dead_letter_queue),
        investigator=_exception_investigator(settings, secrets),
    )
    delivery = DeliveryHandler(
        erp_instances=ErpInstancesResolver(erp_instances, secrets),
        orders_read=OrderReaderAdapter(
            projections, TenancyCustomerDirectory(bindings), repository=repo
        ),
        orders_cmd=OrderCommandAdapter(repo),
        adapter_for=adapter_for,
        failures=OrderConflictRecorder(conflicts, projections),
        check_recorder=lambda eid, ok, note: erp_instances_checks.record_check(
            eid, "sending", "passed" if ok else "failed", note=note
        ),
        request_tracker=lambda eid: erp_instances_checks.track_request(ErpInstanceId(eid)),
        retry_policy_for=type_document_service.get_live_retry_policy,
    )
    projector = OrderProjector(projections, locator=locator)

    webhook_endpoints = InMemoryWebhookEndpointRepository()
    webhook_deliveries = InMemoryWebhookDeliveryRepository()
    webhook_dispatcher = WebhookDispatchService(
        endpoints=webhook_endpoints,
        deliveries=webhook_deliveries,
        secrets=secrets,
        sender=HttpWebhookSender(),
        orders=projections,
        resellers=resellers,
        email_sender=email_sender,
    )

    bus.subscribe("projections", projector.handle)
    bus.subscribe("order-processing", processor.handle, event_types={"OrderSubmitted"})
    bus.subscribe("order-delivery", delivery.handle, event_types={"OrderReadyForDelivery"})
    bus.subscribe(
        "order-fulfillment",
        order_fulfillment_consumer.handle,
        event_types={"ShipmentRecorded", "InvoiceRecorded"},
    )
    bus.subscribe(
        "webhook-dispatch", webhook_dispatcher.handle, event_types=set(DISPATCHABLE_EVENT_TYPES)
    )

    ingress = InboundWebhookService(
        secrets=ErpInstanceWebhookSecretResolver(erp_instances, secrets),
        dedup=InMemoryDedupStore(),
        inbox=InMemoryEventInbox(),
        locator=locator,
        order_status=StatusApplier(repo),
        divergences=StatusDivergenceRecorder(conflicts, projections),
        refresh=_webhook_refresh(
            ErpInstancesResolver(erp_instances, secrets),
            adapter_for,
            _erp_shipment_sync(repo, shipment_service),
            _erp_invoice_sync(repo, invoice_service),
        ),
        status_resolver=type_document_service.resolve_canonical_status,
    )

    # Same knob as _memory_erp_adapter: "stub" keeps everything fake and offline (tests),
    # otherwise the memory profile's probe and adapter-eligibility check are the same real
    # ones the postgres profile uses — a erp_instance that works isn't shown as "needs mapping".
    if settings.erp_adapter_mode == "stub":
        erp_probe: ErpProbe = StubErpProbe()
        has_adapter: Callable[[str], bool] = lambda _erp_type: False  # noqa: E731
        native_erp_probe: NativeConnectionProbe | None = None
    else:
        erp_probe = GenericErpProbe(
            secrets, allow_private_addresses=settings.erp_probe_allow_private_addresses
        )
        has_adapter = _has_adapter_for(settings)
        native_erp_probe = _native_erp_probe_for(settings)
    mapping_jobs: MappingJobRepository = InMemoryMappingJobRepository()
    mapping_proposer: MappingProposer = StubMappingProposer()
    mapping_service = MappingService(
        mapping_jobs,
        InMemoryCanonicalSchemaRepository(),
        StubAdapterRunLauncher(),
        erp_probe,
        secrets,
        erp_instances,
        # Same real-or-stub signal as above: a custom/"Other" ERP with no registry entry
        # still shows NEEDS_MAPPING (the onboarding flow stays testable), but NetSuite/Odoo
        # correctly show ADAPTER_READY instead of a mapping prompt that has nothing to do.
        has_adapter,
    )
    sample_request_suggestion = SampleRequestSuggestionService(
        mapping_service, StubSampleRequestSuggester()
    )
    order_service = OrderService(repo)
    quote_order_intake = QuoteOrderIntake(order_service, quote_service)

    # No scheduler/worker process in this profile (see src/worker/main.py — it requires
    # APP_PROFILE=postgres). The sweeper itself is profile-agnostic, so it's built here too;
    # the `discoverOrders` GraphQL mutation is what calls it on demand.
    erp_instances_resolver = ErpInstancesResolver(erp_instances, secrets)

    def discover(erp_instance_id: ErpInstanceId) -> list[str]:
        return _discover_new_orders(
            erp_instance_id,
            erp_instances_resolver=erp_instances_resolver,
            adapter_for=adapter_for,
            bindings=bindings,
            quote_service=quote_service,
            order_service=order_service,
        )

    reconcile_sweeper = ReconcileSweeper(
        erp_instances=erp_instances_resolver,
        adapter_for=adapter_for,
        locator=locator,
        order_status=StatusApplier(repo),
        sync_shipments=_erp_shipment_sync(repo, shipment_service),
        sync_invoices=_erp_invoice_sync(repo, invoice_service),
        discover=discover,
        divergences=StatusDivergenceRecorder(conflicts, projections),
        value_divergences=ValueConflictRecorder(
            conflicts, projections, OrderReaderAdapter(projections)
        ),
        status_resolver=type_document_service.resolve_canonical_status,
        check_recorder=lambda eid, ok, note: erp_instances_checks.record_check(
            eid, "reading", "passed" if ok else "failed", note=note
        ),
        request_tracker=lambda eid: erp_instances_checks.track_request(ErpInstanceId(eid)),
    )

    container = Container(
        settings=settings,
        order_service=order_service,
        projections=projections,
        ingress=ingress,
        bus=bus,
        drain=bus.run_until_empty,
        erp_instances=erp_instances,
        connection_drafts=connection_drafts,
        bindings=bindings,
        resellers=resellers,
        order_processor=processor,
        delivery_handler=delivery,
        order_projector=projector,
        reconcile_sweeper=reconcile_sweeper,
        # Keycloak when KEYCLOAK_ISSUER is set, otherwise the header stub (same as before).
        identity=_resolve_identity_provider(settings),
        event_store=event_store,
        webhook_endpoints=webhook_endpoints,
        webhook_deliveries=webhook_deliveries,
        webhook_dispatcher=webhook_dispatcher,
        secrets=secrets,
        erp_probe=erp_probe,
        native_erp_probe=native_erp_probe,
        facts=BusFactPublisher(bus),
        shipment_service=shipment_service,
        invoice_service=invoice_service,
        order_fulfillment_consumer=order_fulfillment_consumer,
        orders=repo,
        quote_service=quote_service,
        quote_order_intake=quote_order_intake,
        quotes=quotes,
        email_sender=email_sender,
        po_extraction=po_extraction,
        subsidiaries=subsidiaries,
        subsidiary_routes=subsidiary_routes,
        mapping_service=mapping_service,
        conflicts=conflicts,
        conflict_explainer=_conflict_explainer(settings, secrets),
        dead_letters=dead_letters,
        mapping_jobs=mapping_jobs,
        mapping_proposer=mapping_proposer,
        # memory profile has no worker — process the just-submitted job inline (offline stub)
        mapping_process_pending=lambda: process_pending_jobs(mapping_jobs, mapping_proposer),
        sample_request_suggestion=sample_request_suggestion,
        has_adapter=has_adapter,
        adapter_for=adapter_for,
        user_admin=_resolve_user_admin(settings, secrets),
        signin_invites=InMemorySignInInviteRepository(),
        type_document_service=type_document_service,
        mapping_chat_proposer=mapping_chat_proposer,
        connection_override_proposer=connection_override_proposer,
        approvals=approvals,
    )
    if settings.demo_reject_erp_customers:
        _seed_demo_conflicts(container, repo)
    return container


def _resolve_adapter_for(
    settings: Settings, type_document_service: TypeDocumentService | None = None
) -> Callable[[str], ErpAdapter]:
    """`erp_adapter_mode="stub"` overrides every ERP type with the deterministic stub
    (local dev/testing, no real HTTP). Otherwise dispatch through the adapter registry —
    see `integration/infrastructure/registry.py` for how a new ERP gets added here."""
    if settings.erp_adapter_mode == "stub":
        stub = StubErpAdapter()
        return lambda _erp_type: stub

    registry = build_adapter_registry(settings, type_document_service)

    def resolve(erp_type: str) -> ErpAdapter:
        adapter = registry.get(erp_type)
        if adapter is None:
            raise UnknownErpType(erp_type)
        return adapter

    return resolve


def _secret_refs_for_erp_type(
    erp_instances: ErpInstanceRepository,
) -> Callable[[str], dict[str, str]]:
    """BE-08's `secrets` document check: every active erp_instance of this erp_type, mapped
    to whether it has a `secret_ref` at all (not a live call to the secret store — this
    stays request-cheap; a `secret_ref` that's set but no longer resolves is a connection
    health problem the existing connection-health check already surfaces, not this one)."""

    def lookup(erp_type: str) -> dict[str, str]:
        return {
            i.erp_instance_id: i.secret_ref
            for i in erp_instances.list_active()
            if i.erp_type == erp_type
        }

    return lookup


def _has_adapter_for(settings: Settings) -> Callable[[str], bool]:
    """ADR-0021's `hasAdapter` — always reflects the *real* adapter registry, regardless
    of `erp_adapter_mode`. Deliberately independent of `_resolve_adapter_for`'s stub
    override: that mode fakes *delivery* for local testing, but mapping-eligibility
    (ADR-0022) should still ask "does real code exist", not "are we pretending it does"."""
    registry = build_adapter_registry(settings)
    return lambda erp_type: erp_type in registry


def _native_erp_probe_for(settings: Settings) -> NativeConnectionProbe:
    """Delegates "test connection" to the real adapter's own `test_connection`, when it
    has one — NetSuite's real auth is a per-request OAuth1 signature the generic
    `erp_probe` strategies can't produce (see `NativeConnectionProbe`'s docstring). Falls
    back to the generic probe (returns `None`) for any erp_type without one, e.g. Odoo."""
    registry = build_adapter_registry(settings)

    def probe(
        erp_type: str, base_url: str, credentials: dict[str, str], secret: str
    ) -> ProbeSample | None:
        adapter = registry.get(erp_type)
        test_connection_detail = getattr(adapter, "test_connection_detail", None)
        if test_connection_detail is None:
            return None
        target = ErpTarget(
            erp_type=erp_type, base_url=base_url, credentials=credentials, secret=secret
        )
        # BE-12: the status code (when there is one) lets `ErpInstanceService` tell a
        # sign-in rejection (401/403) from any other failure without parsing `error`'s text.
        error, status_code = test_connection_detail(target)
        return ProbeSample(
            label="test", text=None if error else "connected", error=error, status_code=status_code
        )

    return probe


def _resolve_user_admin(settings: Settings, secrets: SecretStore) -> KeycloakAdminClient | None:
    """None when Keycloak isn't configured, or its admin-api client secret isn't available —
    the User Settings page degrades to "unavailable" rather than fail the whole container.
    The secret is a fixed value baked into keycloak-realm-export.json (not independently
    sensitive) - same Key Vault pattern as anthropic-api-key, env var as a local-dev override."""
    if not settings.keycloak_issuer:
        return None
    client_secret = settings.keycloak_admin_client_secret
    if not client_secret:
        try:
            client_secret = secrets.get_secret("keycloak-admin-client-secret")
        except SecretNotFound:
            return None
    return KeycloakAdminClient(
        issuer=settings.keycloak_issuer,
        client_id=settings.keycloak_admin_client_id,
        client_secret=client_secret,
    )


def _resolve_identity_provider(settings: Settings) -> IdentityProvider:
    """Real verification once the identity env vars are configured; the header stub until
    then (so the postgres profile stays usable without an identity provider set up yet)."""
    # Keycloak takes priority: it's the IdentityProvider actually standing today (no real
    # Entra External ID tenant exists — Entra app creation is blocked in this sandbox, see
    # ADR-0023). Entra stays available for whenever that changes.
    if settings.keycloak_issuer:
        return KeycloakIdentityProvider(
            issuer=settings.keycloak_issuer,
            client_id=settings.keycloak_client_id,
        )
    if settings.entra_tenant_id and settings.entra_client_id:
        return EntraIdentityProvider(
            tenant_id=settings.entra_tenant_id,
            client_id=settings.entra_client_id,
            tenant_claim_name=settings.entra_tenant_claim_name,
        )
    log.warning(
        "KEYCLOAK_ISSUER/ENTRA_TENANT_ID+ENTRA_CLIENT_ID not set — using the header stub, "
        "not real auth"
    )
    return HeaderStubIdentityProvider()


def _resolve_secret_store(settings: Settings) -> SecretStore:
    assert settings.azure_key_vault_uri, "AZURE_KEY_VAULT_URI required"
    return KeyVaultSecretStore(
        settings.azure_key_vault_uri,
        managed_identity_client_id=settings.azure_managed_identity_client_id,
    )


def _any_llm_provider_configured(settings: Settings) -> bool:
    """Memory profile's own graceful-degradation check (same shape as `_email_sender`'s
    SMTP_HOST check): whether `_llm_client` has anything to work with, so the mapping
    chat can use the real LLM-backed proposer when a provider is configured even in the
    memory profile, instead of being hardcoded to the stub regardless of credentials."""
    import os

    return bool(
        settings.mapping_llm_provider
        or settings.llm_provider
        or settings.foundry_endpoint
        or os.environ.get("ANTHROPIC_API_KEY")
    )


def _llm_client(settings: Settings, secrets: SecretStore) -> LlmClient:
    """ADR-0023: which cloud's LLM client backs `MappingProposer`/sample-request
    suggestions. The API key is never a plaintext env var — same "secrets never
    in plaintext" rule as every other credential (SECURITY-12, `secrets/store.py`) —
    it's read from Key Vault through the same `SecretStore` port everything else uses.

    Cloud-agnostic provider selection: `mapping_llm_provider` (if set) overrides the
    general `llm_provider`. When not set, defaults to openai (if a Foundry endpoint is
    configured — infra/azure deploys an OpenAI-format model there), else anthropic
    else anthropic. "foundry" (Claude via Foundry) and "bedrock" must be chosen explicitly.
    """
    provider = settings.mapping_llm_provider
    if not provider:
        provider = settings.llm_provider
    if not provider:
        provider = "openai" if settings.foundry_endpoint else "anthropic"

    if provider == "openai":
        if not settings.foundry_endpoint:
            raise RuntimeError(
                "FOUNDRY_ENDPOINT required for mapping_llm_provider=openai "
                "(e.g., https://<region>.api.foundry.azure.com/...)"
            )
        api_key = settings.foundry_api_key or secrets.get_secret("foundry-api-key")
        return OpenAiLlmClient(
            settings.foundry_endpoint,
            api_key=api_key,
            model_id=settings.mapping_openai_model,
        )
    elif provider == "foundry":
        if not settings.foundry_endpoint:
            raise RuntimeError(
                "FOUNDRY_ENDPOINT required for llm_provider=foundry "
                "(e.g., https://<region>.api.foundry.azure.com/...)"
            )
        api_key = settings.foundry_api_key or secrets.get_secret("foundry-api-key")
        return AzureFoundryLlmClient(
            settings.foundry_endpoint,
            api_key=api_key,
            model_id=settings.mapping_anthropic_model,
        )
    elif provider == "anthropic":
        import os

        api_key = os.environ.get("ANTHROPIC_API_KEY") or secrets.get_secret("anthropic-api-key")
        return AnthropicLlmClient(settings.mapping_anthropic_model, api_key=api_key)
    elif provider == "bedrock":
        return BedrockLlmClient(settings.mapping_bedrock_model_id, settings.aws_region)
    else:
        raise ValueError(
            f"unknown LLM_PROVIDER '{provider}' — valid: bedrock, anthropic, foundry, openai"
        )


def _document_llm_client(settings: Settings, secrets: SecretStore) -> DocumentLlmClient:
    """BE-14's PO-in needs a client that can read a PDF directly (`DocumentLlmClient`),
    which only the two Anthropic-Messages-shaped clients implement (see
    `shared/llm/client.py`'s docstring) — so this doesn't reuse `_llm_client`'s generic
    default (which can resolve to "openai" whenever a Foundry endpoint is configured,
    and that client has no document support). Defaults to "anthropic" instead."""
    import os

    provider = settings.po_extraction_llm_provider or "anthropic"
    if provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY") or secrets.get_secret("anthropic-api-key")
        return AnthropicLlmClient(settings.mapping_anthropic_model, api_key=api_key)
    elif provider == "foundry":
        if not settings.foundry_endpoint:
            raise RuntimeError("FOUNDRY_ENDPOINT required for po_extraction_llm_provider=foundry")
        api_key = settings.foundry_api_key or secrets.get_secret("foundry-api-key")
        return AzureFoundryLlmClient(
            settings.foundry_endpoint, api_key=api_key, model_id=settings.mapping_anthropic_model
        )
    else:
        raise ValueError(
            f"unsupported PO_EXTRACTION_LLM_PROVIDER '{provider}' — PO-in's PDF extraction "
            "needs a document-capable client: valid values are anthropic, foundry"
        )


def _email_sender(settings: Settings) -> EmailSender:
    """BE-14's reseller-facing email. No `SMTP_HOST` (the memory profile's default) logs
    the email instead of sending it — same graceful-degradation shape as the LLM clients
    when their own credentials are unset."""
    if not settings.smtp_host:
        return NullEmailSender()
    return SmtpEmailSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        from_address=settings.smtp_from_address,
        username=settings.smtp_username,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
    )


def _build_postgres_container(settings: Settings) -> Container:
    session_factory = get_session_factory(settings.database_url)
    event_store = PostgresEventStore(session_factory)
    # PostgresEventStore.append writes the outbox row in the same transaction as the
    # event — the repo must not also publish synchronously, or events would be delivered
    # twice (once here, once by the relay). outbox=None, publisher=None is deliberate.
    repo: EventSourcedRepository[Order] = EventSourcedRepository(event_store, Order)
    # Same reasoning as the memory profile: one `events` table, one store, differentiated
    # by aggregate_type + stream_id. Shipment and Invoice publish via the outbox
    # (PostgresEventStore writes the outbox row); the relay
    # delivers them to the `order-fulfillment` queue, whose consumer bumps the order's
    # scores (ADR-0018). No publisher here, same as the Order repo.
    shipment_service = ShipmentService(EventSourcedRepository(event_store, Shipment))
    invoice_service = InvoiceService(EventSourcedRepository(event_store, Invoice))

    erp_instances = PostgresErpInstanceRepository(session_factory)
    connection_drafts = PostgresConnectionDraftRepository(session_factory)
    bindings = PostgresBindingRepository(session_factory)
    resellers = PostgresResellerRepository(session_factory)
    quotes = PostgresQuoteRepository(session_factory)
    subsidiaries = PostgresSubsidiaryRepository(session_factory)
    subsidiary_routes = PostgresSubsidiaryRouteRepository(session_factory)
    quote_service = QuoteService(quotes, subsidiaries, subsidiary_routes, resellers)
    secrets: SecretStore = _resolve_secret_store(settings)
    email_sender = _email_sender(settings)
    po_extraction = POExtractionService(
        quote_service, lambda: _document_llm_client(settings, secrets)
    )
    identity = _resolve_identity_provider(settings)
    # BE-12: see the memory profile's own `erp_instances_checks` for why `StubErpProbe` is
    # fine here — this instance only ever calls `record_check`, never the probe.
    erp_instances_checks = ErpInstanceService(
        erp_instances, OutboxFactPublisher(session_factory), secrets, StubErpProbe()
    )

    projections = PostgresOrderProjectionStore(session_factory)
    locator = PostgresOrderLocator(session_factory)

    type_document_service = TypeDocumentService(
        PostgresTypeDocumentRepository(session_factory),
        PostgresInstanceOverrideRepository(session_factory),
        secret_ref_lookup=_secret_refs_for_erp_type(erp_instances),
    )
    adapter_for = _resolve_adapter_for(settings, type_document_service)
    conflicts = ConflictService(
        PostgresConflictRepository(session_factory),
        rules=PostgresSeverityRuleRepository(session_factory),
        classifier=_cause_classifier(settings, secrets),
    )
    approvals = ApprovalService(
        PostgresApprovalRepository(session_factory),
        _approval_appliers(type_document_service, quote_service, conflicts),
    )

    erp_instances_resolver = ErpInstancesResolver(erp_instances, secrets)
    status_applier = StatusApplier(repo)

    processor = OrderProcessor(repo, TenancyBindingQuery(bindings))
    order_fulfillment_consumer = OrderFulfillmentConsumer(
        repo, anomalies=OverCountRecorder(conflicts, projections)
    )
    dead_letters = DeadLetterService(
        _dead_letter_queue(settings),
        PostgresResendPurgeHistory(session_factory),
        ai_clusterer=_dead_letter_clusterer(settings, secrets),
        health=_integration_health(settings, demo_queue=None),
        investigator=_exception_investigator(settings, secrets),
    )
    delivery = DeliveryHandler(
        erp_instances=erp_instances_resolver,
        orders_read=OrderReaderAdapter(
            projections, TenancyCustomerDirectory(bindings), repository=repo
        ),
        orders_cmd=OrderCommandAdapter(repo),
        adapter_for=adapter_for,
        failures=OrderConflictRecorder(conflicts, projections),
        check_recorder=lambda eid, ok, note: erp_instances_checks.record_check(
            eid, "sending", "passed" if ok else "failed", note=note
        ),
        request_tracker=lambda eid: erp_instances_checks.track_request(ErpInstanceId(eid)),
        retry_policy_for=type_document_service.get_live_retry_policy,
    )
    projector = OrderProjector(projections, locator=locator)

    ingress = InboundWebhookService(
        secrets=ErpInstanceWebhookSecretResolver(erp_instances, secrets),
        dedup=PostgresDedupStore(session_factory),
        inbox=PostgresEventInbox(session_factory),
        locator=locator,
        order_status=status_applier,
        divergences=StatusDivergenceRecorder(conflicts, projections),
        refresh=_webhook_refresh(
            erp_instances_resolver,
            adapter_for,
            _erp_shipment_sync(repo, shipment_service),
            _erp_invoice_sync(repo, invoice_service),
        ),
        status_resolver=type_document_service.resolve_canonical_status,
    )

    order_service = OrderService(repo)
    quote_order_intake = QuoteOrderIntake(order_service, quote_service)

    def discover(erp_instance_id: ErpInstanceId) -> list[str]:
        return _discover_new_orders(
            erp_instance_id,
            erp_instances_resolver=erp_instances_resolver,
            adapter_for=adapter_for,
            bindings=bindings,
            quote_service=quote_service,
            order_service=order_service,
        )

    reconcile_sweeper = ReconcileSweeper(
        erp_instances=erp_instances_resolver,
        adapter_for=adapter_for,
        locator=locator,
        order_status=status_applier,
        sync_shipments=_erp_shipment_sync(repo, shipment_service),
        sync_invoices=_erp_invoice_sync(repo, invoice_service),
        discover=discover,
        divergences=StatusDivergenceRecorder(conflicts, projections),
        value_divergences=ValueConflictRecorder(
            conflicts, projections, OrderReaderAdapter(projections)
        ),
        status_resolver=type_document_service.resolve_canonical_status,
        check_recorder=lambda eid, ok, note: erp_instances_checks.record_check(
            eid, "reading", "passed" if ok else "failed", note=note
        ),
        request_tracker=lambda eid: erp_instances_checks.track_request(ErpInstanceId(eid)),
    )

    webhook_endpoints = PostgresWebhookEndpointRepository(session_factory)
    webhook_deliveries = PostgresWebhookDeliveryRepository(session_factory)
    webhook_dispatcher = WebhookDispatchService(
        endpoints=webhook_endpoints,
        deliveries=webhook_deliveries,
        secrets=secrets,
        sender=HttpWebhookSender(),
        orders=projections,
        resellers=resellers,
        email_sender=email_sender,
    )

    erp_probe: ErpProbe = GenericErpProbe(
        secrets, allow_private_addresses=settings.erp_probe_allow_private_addresses
    )
    native_erp_probe = _native_erp_probe_for(settings)
    mapping_jobs: MappingJobRepository = PostgresMappingJobRepository(session_factory)
    mapping_proposer: MappingProposer = LlmMappingProposer(_llm_client(settings, secrets))
    has_adapter = _has_adapter_for(settings)
    mapping_service = MappingService(
        mapping_jobs,
        PostgresCanonicalSchemaRepository(session_factory),
        HttpAdapterRunLauncher(settings.agent_service_url, settings.agent_api_token),
        erp_probe,
        secrets,
        erp_instances,
        has_adapter,
    )
    sample_request_suggestion = SampleRequestSuggestionService(
        mapping_service, LlmSampleRequestSuggester(_llm_client(settings, secrets))
    )
    mapping_chat_proposer: FieldMappingChatProposer = LlmFieldMappingChatProposer(
        lambda: _llm_client(settings, secrets)
    )
    connection_override_proposer: ConnectionOverrideProposer = LlmConnectionOverrideProposer(
        lambda: _llm_client(settings, secrets)
    )

    return Container(
        settings=settings,
        order_service=order_service,
        projections=projections,
        ingress=ingress,
        bus=None,
        drain=lambda: None,
        erp_instances=erp_instances,
        connection_drafts=connection_drafts,
        bindings=bindings,
        resellers=resellers,
        order_processor=processor,
        delivery_handler=delivery,
        order_projector=projector,
        reconcile_sweeper=reconcile_sweeper,
        identity=identity,
        event_store=event_store,
        webhook_endpoints=webhook_endpoints,
        webhook_deliveries=webhook_deliveries,
        webhook_dispatcher=webhook_dispatcher,
        secrets=secrets,
        erp_probe=erp_probe,
        native_erp_probe=native_erp_probe,
        facts=OutboxFactPublisher(session_factory),
        shipment_service=shipment_service,
        invoice_service=invoice_service,
        order_fulfillment_consumer=order_fulfillment_consumer,
        orders=repo,
        quote_service=quote_service,
        quote_order_intake=quote_order_intake,
        quotes=quotes,
        email_sender=email_sender,
        po_extraction=po_extraction,
        subsidiaries=subsidiaries,
        subsidiary_routes=subsidiary_routes,
        mapping_service=mapping_service,
        conflicts=conflicts,
        conflict_explainer=_conflict_explainer(settings, secrets),
        dead_letters=dead_letters,
        mapping_jobs=mapping_jobs,
        mapping_proposer=mapping_proposer,
        # the `mapping` worker role runs the LLM off the request path — not inline here
        mapping_process_pending=lambda: 0,
        sample_request_suggestion=sample_request_suggestion,
        has_adapter=has_adapter,
        adapter_for=adapter_for,
        user_admin=_resolve_user_admin(settings, secrets),
        signin_invites=PostgresSignInInviteRepository(session_factory),
        type_document_service=type_document_service,
        mapping_chat_proposer=mapping_chat_proposer,
        connection_override_proposer=connection_override_proposer,
        approvals=approvals,
    )
