"""Back-office GraphQL schema. Requires one of the three back-office roles (ADMIN,
INTEGRATION, ORDER_OPS); may expose ERP identity.

Admin mutations here are thin wrappers around already-built application services
(`ErpInstanceService`, `BindingService`, `QuoteService`, fulfillment services) — this
schema holds no new business logic.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import httpx
import strawberry
from strawberry.extensions import QueryDepthLimiter

if TYPE_CHECKING:
    # `strawberry.scalars.JSON` is a `NewType` instance, not a type form, so type
    # checkers reject it in annotation position ("expected a type form, got instance
    # of NewType"). Alias it to `Any` for the checker; at runtime it stays the real
    # Strawberry scalar below, so the generated schema keeps its `JSON` scalar.
    JSON = Any
else:
    JSON = strawberry.scalars.JSON

# BE-18: resolves a real connection's `ErpTarget` and an order's partner-customer id —
# `src.composition` is already an `src.api` dependency (see `app.py`/`context.py`), just
# never imported at runtime from this module before.
from src.composition import ErpInstancesResolver, TenancyCustomerDirectory
from src.modules.integration.conflicts.domain.categories import LABELS, ConflictCategory, classify
from src.modules.integration.conflicts.domain.grouping import group_open_conflicts
from src.modules.integration.conflicts.domain.models import (
    OPEN_STATUSES,
    ConflictActionOutcome,
    ConflictActionStatus,
    ConflictClosed,
    ConflictExplanationUnavailable,
    ConflictNotFound,
    ConflictStatus,
    OrderConflict,
    Resolution,
    SeverityRule,
)
from src.modules.integration.deadletters.domain.models import (
    ClusterVerdict,
    DeadLetter,
    DeadLetterActionOutcome,
    DeadLetterCluster,
    HealthPoint,
    Investigation,
    ResendPurgeRecord,
)
from src.modules.integration.erp.application.ports import UnknownErpType
from src.modules.integration.erp.config_engine.application.ports import (
    ProfileHttpError,
    TransportError,
)
from src.modules.integration.erp.config_engine.domain.mapping import HoldForReview, MappingError
from src.modules.integration.erp.config_engine.domain.models import WRITE_OPERATIONS
from src.modules.integration.erp.config_engine.infrastructure.http_executor import (
    OdooJsonRpcSender,
    RestHttpSender,
)
from src.modules.integration.erp.type_document.domain.errors import (
    InvalidDocument,
    StaleOverride,
    StaleVersion,
    TypeDocumentNotFound,
)
from src.modules.integration.mapping.domain.canonical_order_schema import (
    build_canonical_order_fields_csv,
)
from src.modules.integration.mapping.domain.errors import (
    CanonicalSchemaNotFound,
    EmptyCanonicalSchema,
    ErpInstanceNotFound,
    ErpTypeNotEligible,
    MappingJobNotFound,
    MappingNotReady,
    NoCanonicalFields,
    ProbeFailed,
)
from src.modules.integration.webhooks_outbound.application.service import WebhookEndpointService
from src.modules.integration.webhooks_outbound.domain.errors import WebhookEndpointNotFound
from src.modules.integration.webhooks_outbound.domain.models import DeliveryStatus, WebhookDelivery
from src.modules.integration.webhooks_outbound.infrastructure.http_sender import HttpWebhookSender
from src.modules.reference.approvals.domain.errors import (
    ApprovalNotFound,
    ApprovalNotPending,
    SelfApprovalNotAllowed,
)
from src.modules.reference.approvals.domain.models import ApprovalRequest, ApprovalStatus
from src.modules.reference.connection_drafts.application.service import ConnectionDraftService
from src.modules.reference.connection_drafts.domain.errors import ConnectionDraftNotFound
from src.modules.reference.erp_instances.application.service import ErpInstanceService
from src.modules.reference.erp_instances.domain.erp_catalog import ERP_CATALOG, find_erp
from src.modules.reference.erp_instances.domain.errors import (
    ErpInstanceNotFound as ErpInstanceNotFoundRef,
)
from src.modules.reference.erp_instances.domain.models import normalize_erp_type
from src.modules.reference.signin_invites.application.service import SignInInviteService
from src.modules.reference.tenancy.application.service import BindingService
from src.modules.sales.ordering.application.adapters import OrderReaderAdapter
from src.modules.sales.ordering.domain.errors import OrderInvalidTransition
from src.modules.sales.quoting.application.po_extraction_service import (
    PurchaseOrderDraft,
    UnsupportedPdf,
)
from src.modules.sales.quoting.domain.errors import (
    NoErpRouteConfigured,
    PriceNotQuoted,
    QuoteNotFound,
    QuoteNotValid,
    ResellerPaused,
)
from src.modules.sales.quoting.domain.models import EndCustomer, QuoteLine
from src.shared.erp_auth import AuthType
from src.shared.erp_probe import SampleRequestSpec
from src.shared.money import Money, TaxRate
from src.shared.search import SearchCandidate, rank_matches
from src.shared.types import BindingId, ErpInstanceId, OrderId, TenantId, WebhookEndpointId

from .types import (
    AdapterRunType,
    ApprovalRequestType,
    AuthConfigInput,
    BindingType,
    CanonicalSchemaType,
    ChatHistoryEntryInput,
    ChatProposalReplyType,
    ConflictActionOutcomeType,
    ConflictExplanationType,
    ConflictFieldType,
    ConflictGroupType,
    ConnectionCheckType,
    ConnectionDraftPatchInput,
    ConnectionDraftType,
    ConnectionIncidentType,
    ConnectionOverrideReplyType,
    DeadLetterActionOutcomeType,
    DeadLetterClusterType,
    DeadLetterType,
    DocumentCheckType,
    DocumentViewType,
    DryRunCheckType,
    DryRunReceiveType,
    DryRunResultType,
    ErpCompanyType,
    ErpFieldType,
    ErpInstanceType,
    ErpRouteType,
    ErpTypeType,
    ErrorRuleType,
    ErrorSettingsType,
    ExampleRunType,
    FieldMappingType,
    FieldTestResultType,
    GlobalSearchResultType,
    HealthPointType,
    InvestigationType,
    LocationType,
    MappingEntryType,
    MappingJobType,
    MoneyType,
    NotificationType,
    OperatorOrder,
    OperatorOrderLineType,
    OperatorPartiesType,
    OperatorTimelineEntryType,
    OrderConflictType,
    OrderEventType,
    OrderFilterInput,
    OrderLineRequestInput,
    OrderPageType,
    OverrideExampleCheckType,
    OwnChangeType,
    PollingConfigType,
    PreparedRequestType,
    ProbeSampleType,
    ProposedFieldChangeType,
    ProposedFieldOverrideType,
    PurchaseOrderDraftType,
    PurchaseOrderLineType,
    QuoteLineInput,
    QuoteLineType,
    QuoteType,
    RequestLimitType,
    RequestPartType,
    ResellerType,
    ResellerUsageEntryType,
    ResendOrderUpdateResultType,
    ResendPurgeRecordType,
    ResponseValueType,
    RetryPolicyType,
    RunResultType,
    SampleFileInput,
    SampleOrderType,
    SampleRequestInput,
    SaveDocumentResultType,
    SecretInfoType,
    SeverityRuleType,
    SignInInviteType,
    StatusRuleType,
    StatusTrialTraceType,
    StatusTrialType,
    SubsidiaryProblemType,
    SubsidiaryResellerUsageType,
    SubsidiaryType,
    SuggestedRequestType,
    TesterConnectionType,
    TesterOperationType,
    TesterSetupType,
    UrlSegmentType,
    UserType,
    WebhookEndpointCreatedType,
    WebhookEndpointType,
    WebhookTestResultType,
)

if TYPE_CHECKING:
    from strawberry.types import Info

    from src.modules.integration.conflicts.domain.grouping import ConflictGroup
    from src.modules.integration.erp.type_document.application.service import (
        DocumentView as DocumentServiceView,
    )
    from src.modules.integration.erp.type_document.application.service import (
        MergedFieldMapping,
    )
    from src.modules.integration.erp.type_document.domain.chat_proposal import ChatProposalReply
    from src.modules.integration.erp.type_document.domain.checks import DocumentCheck
    from src.modules.integration.erp.type_document.domain.connection_override_proposal import (
        ConnectionOverrideReply,
        OverridableField,
    )
    from src.modules.integration.erp.type_document.domain.evaluate import ExampleRun
    from src.modules.integration.erp.type_document.domain.models import FieldMapping, StatusRuleSpec
    from src.modules.integration.mapping.domain.models import (
        AdapterRunResult,
        MappingJob,
    )
    from src.modules.integration.mapping.domain.request_suggestion import SuggestedSampleRequest
    from src.modules.integration.webhooks_outbound.application.ports import (
        WebhookEndpoint,
        WebhookEndpointRepository,
    )
    from src.modules.reference.connection_drafts.domain.models import ConnectionDraft
    from src.modules.reference.erp_instances.domain.models import ErpInstance
    from src.modules.reference.tenancy.domain.models import Reseller, TenantErpInstanceBinding
    from src.modules.sales.ordering.projections.read_models import OperatorOrderView
    from src.modules.sales.quoting.domain.models import Quote, Subsidiary
    from src.shared.erp_probe import ProbeSample
    from src.shared.identity import AdminUser

    from ..context import GraphQLContext

from ..context import ADMIN, BACK_OFFICE_ROLES

logger = logging.getLogger(__name__)


def _money_to_gql(money: Money | None) -> MoneyType | None:
    return None if money is None else MoneyType(amount=str(money.amount), currency=money.currency)


_ORDER_RANGE_DAYS = {"7d": 7, "30d": 30, "90d": 90}
_ORDER_PAGE_SIZE = 25  # matches ui/src/data/orders/api.ts's own PAGE_SIZE


def _display_status(status: str, has_open_conflict: bool) -> str:
    """BE-07: the admin UI's five-value status, computed from the four raw enums (really
    just `status` here — `fulfillment_status`/`delivery_status`/`invoice_status` describe
    shipping/billing progress on a CONFIRMED/CLOSED order, not which of the five buckets
    it's in) plus whether an open conflict is blocking it. Order of checks matters:
    REJECTED/CLOSED/CANCELLED are decided outcomes, shown as such even if a conflict is
    still open on them; RETRYING is checked before the open-conflict test, since a retrying
    order always has one (the failed delivery that's retrying) and "waiting on redelivery"
    is more specific than generic "held"; an open conflict otherwise wins over CONFIRMED
    (e.g. a post-confirmation value-divergence conflict). CANCELLED -> "closed" is a judgment
    call: the UI's five values have no "cancelled", and both are terminal/done, un-fulfilled
    states from an operator's point of view."""
    if status == "REJECTED":
        return "rejected"
    if status in ("CLOSED", "CANCELLED"):
        return "closed"
    if status == "RETRYING":
        return "waiting"
    if has_open_conflict:
        return "held"
    if status == "CONFIRMED":
        return "confirmed"
    return "waiting"  # SUBMITTED | VALIDATED | ACCEPTED | SENT_TO_ERP


def _has_problem(display_status: str, has_failed_delivery: bool) -> bool:
    """Broader than "has an open conflict" per `OrderSummary.hasProblem`'s own comment
    (ui/src/data/orders/types.ts): rejected, held or waiting, OR an update that could not
    be delivered — which can be true even on a CONFIRMED order."""
    return display_status in ("rejected", "held", "waiting") or has_failed_delivery


def _open_conflict_order_ids(ctx: GraphQLContext) -> set[str]:
    """One pass over every conflict, reused across every row of one `orderPage`/`order`
    call rather than redone per order — same shape as `_held_order_counts`/`_owning_info`
    above. ponytail: scans every conflict; add a by-order-id index if volume ever makes
    that matter."""
    return {
        c.order_id for c in ctx.container.conflicts.list() if ctx.container.conflicts.is_open(c)
    }


def _failed_delivery_order_ids(ctx: GraphQLContext) -> set[str]:
    """Same shape as `_open_conflict_order_ids`, for webhook deliveries that exhausted
    their retries."""
    return {
        d.order_id
        for d in ctx.container.webhook_deliveries.list_all()
        if d.status is DeliveryStatus.FAILED
    }


def _global_search_candidates(ctx: GraphQLContext) -> list[SearchCandidate]:
    """BE-03: one `SearchCandidate` per order/connection/subsidiary/reseller/open
    conflict, for the top-nav box's literal search. Builds straight from the same raw
    projections/domain objects the other list queries already read (never the full
    `_order_to_gql`/`_erp_instance_to_gql` conversions — a nav search needs only an id,
    a title and a subtitle, not an order's lines or a connection's checks)."""
    candidates: list[SearchCandidate] = []

    resellers = ctx.container.resellers.list_all()
    reseller_name_by_tenant = {str(r.tenant_id): r.name for r in resellers}

    for view in ctx.container.projections.list_operator_views():
        reseller_name = reseller_name_by_tenant.get(view.tenant_id, view.tenant_id)
        candidates.append(
            SearchCandidate(
                entity_type="order",
                id=view.order_id,
                title=view.client_reference or view.order_id,
                subtitle=f"Order · {reseller_name}",
                fields=(
                    view.order_id,
                    view.client_reference,
                    view.erp_order_id or "",
                    view.parties.end_customer_name,
                    reseller_name,
                ),
            )
        )

    for instance in ctx.container.erp_instances.list_all():
        candidates.append(
            SearchCandidate(
                entity_type="connection",
                id=str(instance.erp_instance_id),
                title=instance.label,
                subtitle=f"Connection · {instance.erp_type}",
                fields=(str(instance.erp_instance_id), instance.label, instance.erp_type),
            )
        )

    for company in ctx.container.quote_service.list_subsidiaries():
        candidates.append(
            SearchCandidate(
                entity_type="subsidiary",
                id=company.subsidiary_id,
                title=company.name,
                subtitle=f"Subsidiary · {company.country}",
                fields=(company.subsidiary_id, company.name),
            )
        )

    for reseller in resellers:
        candidates.append(
            SearchCandidate(
                entity_type="reseller",
                id=str(reseller.tenant_id),
                title=reseller.name,
                subtitle="Reseller",
                fields=(str(reseller.tenant_id), reseller.name),
            )
        )

    for conflict in ctx.container.conflicts.list():
        if not ctx.container.conflicts.is_open(conflict):
            continue
        category = conflict.category or classify(conflict.reason_code, conflict.reason).value
        try:
            label = LABELS[ConflictCategory(category)]
        except ValueError:
            label = category
        candidates.append(
            SearchCandidate(
                entity_type="conflict",
                id=conflict.conflict_id,
                title=label,
                subtitle=f"Conflict · order {conflict.order_id}",
                fields=(conflict.conflict_id, conflict.order_id, conflict.reason, label),
            )
        )

    return candidates


def _order_to_gql(
    ctx: GraphQLContext,
    view: OperatorOrderView,
    *,
    open_conflict_order_ids: set[str],
    failed_delivery_order_ids: set[str],
) -> OperatorOrder:
    display_status = _display_status(view.status, view.order_id in open_conflict_order_ids)
    erp_instance = (
        ctx.container.erp_instances.get(ErpInstanceId(view.owning_erp_instance_id))
        if view.owning_erp_instance_id
        else None
    )
    return OperatorOrder(
        order_id=view.order_id,
        tenant_id=view.tenant_id,
        client_reference=view.client_reference,
        status=view.status,
        owning_erp_instance_id=view.owning_erp_instance_id,
        erp_order_id=view.erp_order_id,
        lines=[
            OperatorOrderLineType(
                product_key=line.product_key,
                quantity=line.quantity,
                unit_of_measure=line.unit_of_measure,
                line_id=line.line_id,
                kind=line.kind,
                unit_price=_money_to_gql(line.unit_price),
                line_total=_money_to_gql(line.line_total),
                shipped_quantity=line.shipped_quantity,
                delivered_quantity=line.delivered_quantity,
                invoiced_quantity=line.invoiced_quantity,
                scheduled_date=line.scheduled_date,
                order_id=view.order_id,
            )
            for line in view.lines
        ],
        timeline=[
            OperatorTimelineEntryType(status=t.status, occurred_at=t.occurred_at)
            for t in view.timeline
        ],
        subtotal=_money_to_gql(view.subtotal),
        fulfillment_status=view.fulfillment_status,
        delivery_status=view.delivery_status,
        invoice_status=view.invoice_status,
        parties=OperatorPartiesType(
            end_customer_name=view.parties.end_customer_name,
            ship_to=view.parties.ship_to,
            subsidiary_id=view.parties.subsidiary_id,
            quote_id=view.parties.quote_id,
        ),
        display_status=display_status,
        has_problem=_has_problem(display_status, view.order_id in failed_delivery_order_ids),
        connection_label=erp_instance.label if erp_instance is not None else None,
        client_reference_is_erp_native=view.client_reference_is_erp_native,
    )


def _order_matches_filter(
    view: OperatorOrderView,
    display_status: str,
    has_problem: bool,
    reseller_name: str,
    f: OrderFilterInput,
) -> bool:
    if f.range:
        days = _ORDER_RANGE_DAYS.get(f.range)
        received_at = view.timeline[0].occurred_at if view.timeline else None
        if days is not None and received_at:
            try:
                received = datetime.fromisoformat(received_at)
            except ValueError:
                received = None
            if received is not None:
                if received.tzinfo is None:
                    received = received.replace(tzinfo=UTC)
                if received < datetime.now(UTC) - timedelta(days=days):
                    return False
    if f.has_problem and not has_problem:
        return False
    if f.status and display_status != f.status:
        return False
    if f.subsidiary_id and view.parties.subsidiary_id != f.subsidiary_id:
        return False
    if f.q:
        q = f.q.lower()
        haystack = " ".join(
            [view.order_id, view.client_reference, view.erp_order_id or "", reseller_name]
        ).lower()
        if q not in haystack:
            return False
    return True


def _own_changes_to_gql(ctx: GraphQLContext, erp_instance: ErpInstance) -> list[OwnChangeType]:
    """BE-12: `ownChanges` is a read projection of this connection's own `InstanceOverride`
    (BE-08/17) — one entry per overridden field/status rule, all sharing that override's
    single draft/live state (there is no per-change approval to read back separately)."""
    override = ctx.container.type_document_service.get_instance_override(
        str(erp_instance.erp_instance_id)
    )
    if override is None:
        return []
    state = "live" if override.status == "live" else "waiting_for_approval"
    changes: list[OwnChangeType] = []
    for field_id, mapping in override.content.field_overrides.items():
        if mapping is not None:
            description = f"{mapping.target}: {mapping.transform}"
        else:
            description = f"{field_id}: removed"
        changes.append(
            OwnChangeType(
                id=field_id,
                kind="field_mapping",
                description=description,
                state=state,
                updated_at=override.updated_at,
                updated_by=override.updated_by,
            )
        )
    for rule_id, rule in override.content.status_rule_overrides.items():
        description = f"{rule.name}: {rule.then}" if rule is not None else f"{rule_id}: removed"
        changes.append(
            OwnChangeType(
                id=rule_id,
                kind="status_rule",
                description=description,
                state=state,
                updated_at=override.updated_at,
                updated_by=override.updated_by,
            )
        )
    return changes


# Same terminal states `worker/main.py`'s `_open_orders_provider` sweeps around — an
# order in one of these will never be read by `ReconcileSweeper` again, so it isn't "open"
# for BE-20's `polling.openOrders` either.
_TERMINAL_ORDER_STATES = frozenset({"CLOSED", "CANCELLED", "REJECTED"})


def _open_order_count(ctx: GraphQLContext, erp_instance_id: str) -> int:
    return sum(
        1
        for v in ctx.container.projections.list_operator_views()
        if v.owning_erp_instance_id == erp_instance_id and v.status not in _TERMINAL_ORDER_STATES
    )


def _erp_instance_to_gql(ctx: GraphQLContext, erp_instance: ErpInstance) -> ErpInstanceType:
    mapping_status = ctx.container.mapping_service.erp_instance_mapping_status
    secret_info = erp_instance.secret_info
    return ErpInstanceType(
        erp_instance_id=str(erp_instance.erp_instance_id),
        erp_type=erp_instance.erp_type,
        label=erp_instance.label,
        base_url=erp_instance.base_url,
        credentials=dict(erp_instance.credentials),
        auth_type=erp_instance.auth_type,
        status=erp_instance.status.value,
        secret_ref=erp_instance.secret_ref,
        has_webhook_secret=erp_instance.webhook_secret_ref is not None,
        has_adapter=ctx.container.has_adapter(erp_instance.erp_type),
        mapping_status=mapping_status(erp_instance),
        health=erp_instance.health,
        checks=[
            ConnectionCheckType(
                kind=c.kind, outcome=c.outcome, at=c.at, note=c.note, answer_ms=c.answer_ms
            )
            for c in erp_instance.all_checks
        ],
        secret_info=(
            SecretInfoType(
                saved_at=secret_info.saved_at,
                saved_by=secret_info.saved_by,
                last4=secret_info.last4,
            )
            if secret_info is not None
            else None
        ),
        environment=erp_instance.environment,
        since=erp_instance.since,
        timeout_seconds=erp_instance.timeout_seconds,
        type_version=ctx.container.type_document_service.current_version(erp_instance.erp_type),
        own_changes=_own_changes_to_gql(ctx, erp_instance),
        owning_subsidiary_id=ctx.container.quote_service.erp_instance_owner(
            str(erp_instance.erp_instance_id)
        ),
        request_limit=RequestLimitType(
            max_concurrent=erp_instance.request_limit, in_use=erp_instance.in_use_requests
        ),
        polling=PollingConfigType(
            open_orders=_open_order_count(ctx, str(erp_instance.erp_instance_id)),
            batch_size=erp_instance.polling.batch_size,
            every_minutes=erp_instance.polling.every_minutes,
            older_than_days=erp_instance.polling.older_than_days,
            older_every_hours=erp_instance.polling.older_every_hours,
        ),
    )


def _connection_draft_to_gql(draft: ConnectionDraft) -> ConnectionDraftType:
    secret_info = draft.secret_info
    draft_secret_info = (
        SecretInfoType(
            saved_at=secret_info.saved_at, saved_by=secret_info.saved_by, last4=secret_info.last4
        )
        if secret_info is not None
        else None
    )
    return ConnectionDraftType(
        draft_id=draft.draft_id,
        type_id=draft.type_id,
        reached_step=draft.reached_step,
        name=draft.name,
        address=draft.address,
        environment=draft.environment,
        sign_in=dict(draft.sign_in),
        secret_info=draft_secret_info,
        subsidiaries=list(draft.subsidiaries),
        mapping=draft.mapping,
    )


def _quote_to_gql(quote: Quote) -> QuoteType:
    return QuoteType(
        quote_id=quote.quote_id,
        tenant_id=str(quote.tenant_id),
        subsidiary_id=quote.subsidiary_id,
        end_customer_name=quote.end_customer.name,
        ship_to=quote.end_customer.ship_to,
        currency=quote.currency,
        valid_from=quote.valid_from.isoformat(),
        valid_until=quote.valid_until.isoformat(),
        routed_to_erp_instance_id=quote.routed_to_erp_instance_id,
        status=quote.status.value,
        lines=[
            QuoteLineType(
                product_key=line.product_key,
                name=line.name,
                kind=line.kind,
                unit_price=MoneyType(
                    amount=str(line.unit_price.amount), currency=line.unit_price.currency
                ),
                unit_of_measure=line.unit_of_measure,
                tax_code=line.tax_rate.code if line.tax_rate else None,
                tax_rate=float(line.tax_rate.rate) if line.tax_rate else None,
                line_discount=_money_to_gql(line.line_discount),
            )
            for line in quote.lines
        ],
    )


def _po_draft_to_gql(draft: PurchaseOrderDraft) -> PurchaseOrderDraftType:
    return PurchaseOrderDraftType(
        quote_id=draft.quote_id,
        po_number=draft.po_number,
        lines=[
            PurchaseOrderLineType(
                product_key=line.product_key,
                description=line.description,
                quantity=line.quantity,
                confidence=line.confidence,
                matched=line.matched,
            )
            for line in draft.lines
        ],
        warnings=draft.warnings,
    )


def _binding_to_gql(binding: TenantErpInstanceBinding) -> BindingType:
    return BindingType(
        binding_id=str(binding.binding_id),
        tenant_id=str(binding.tenant_id),
        erp_instance_id=str(binding.erp_instance_id),
        erp_customer_id=binding.erp_customer_id,
        status=binding.status.value,
    )


def _rule_to_gql(rule: SeverityRule) -> SeverityRuleType:
    return SeverityRuleType(
        category=rule.category,
        label=LABELS[ConflictCategory(rule.category)],
        when_rejected=rule.when_rejected.value,
        when_retrying=rule.when_retrying.value,
    )


def _conflict_to_gql(conflict: OrderConflict) -> OrderConflictType:
    # category/category_source are computed once, in ConflictService.record_failure, not
    # here on every read. None only for a conflict recorded before that column existed -
    # fall back to the rule-only classifier for those, never a live LLM call for old history.
    if conflict.category is not None and conflict.category_source is not None:
        category, category_source = conflict.category, conflict.category_source
    else:
        by_rule = classify(conflict.reason_code, conflict.reason)
        category = by_rule.value
        category_source = "RULE" if by_rule is not ConflictCategory.OTHER else "UNRECOGNISED"
    return OrderConflictType(
        conflict_id=conflict.conflict_id,
        tenant_id=conflict.tenant_id,
        order_id=conflict.order_id,
        reason_code=conflict.reason_code,
        reason=conflict.reason,
        severity=conflict.severity.value,
        status=conflict.status.value,
        attempts=conflict.attempts,
        opened_at=conflict.opened_at.isoformat(),
        sla_due_at=conflict.sla_due_at.isoformat(),
        resolved_at=conflict.resolved_at.isoformat() if conflict.resolved_at else None,
        resolution=conflict.resolution.value if conflict.resolution else None,
        resolution_note=conflict.resolution_note,
        resolved_by=conflict.resolved_by,
        category=category,
        category_source=category_source,
        assigned_to=conflict.assigned_to,
        conflicting_fields=[
            ConflictFieldType(field=f["field"], platform=f["platform"], erp=f["erp"])
            for f in conflict.conflicting_fields
        ],
    )


# BE-22: the Resolved tab's own notion of "closed" — a conflict that was manually
# resolved or dismissed, or that closed itself on a later successful retry
# (`ConflictService.close_for_order`, still `RESOLVED`). Not `OPEN_STATUSES`'
# complement spelled out by hand just to avoid importing `ConflictStatus`'s full
# member list somewhere new — this is the actual, named set `resolvedConflictGroups`
# means by "resolved".
_CLOSED_STATUSES = frozenset({ConflictStatus.RESOLVED, ConflictStatus.DISMISSED})


def _owning_info(ctx: GraphQLContext) -> dict[str, tuple[str, str]]:
    """order_id -> (subsidiary_id, owning_erp_instance_id), one pass over every order
    projection — the same join `_held_order_counts` already does, reused across every
    row of one `conflictGroups`/`connectionIncidents` call rather than redone per order.
    ponytail: this scans every order; add a by-ids projection query if conflict volume
    ever makes that matter."""
    return {
        v.order_id: (v.parties.subsidiary_id, v.owning_erp_instance_id or "")
        for v in ctx.container.projections.list_operator_views()
    }


def _conflicts_pending_approval(ctx: GraphQLContext) -> dict[str, ApprovalRequest]:
    """conflict_id -> its pending `conflict_resolution` approval request, if any. A bulk
    request's `payload["conflict_ids"]` is a JSON-encoded list (BE-01's `payload` is
    `dict[str, str]`, so a single string field carries the whole set) — one request can
    cover many conflict ids, so this expands each one back out."""
    pending: dict[str, ApprovalRequest] = {}
    requests = ctx.container.approvals.list(
        kind="conflict_resolution", status=ApprovalStatus.PENDING
    )
    for request in requests:
        for conflict_id in json.loads(request.payload.get("conflict_ids", "[]")):
            pending[conflict_id] = request
    return pending


def _open_conflict_resolution_approval(
    ctx: GraphQLContext, conflict_ids: list[str], resolution: Resolution, note: str
) -> ApprovalRequest:
    """One request per action, covering every id in it — so an Admin decides once, not
    once per order (BE-06). `subject_id` is the sorted, comma-joined ids: readable, and a
    second request for the exact same set supersedes the first (`ApprovalService.request`)
    rather than piling up a duplicate."""
    return ctx.container.approvals.request(
        "conflict_resolution",
        ",".join(sorted(conflict_ids)),
        {"conflict_ids": json.dumps(conflict_ids), "resolution": resolution.value, "note": note},
        ctx.username,
    )


def _conflict_group_to_gql(
    group: ConflictGroup, pending: dict[str, ApprovalRequest]
) -> ConflictGroupType:
    return ConflictGroupType(
        group_id=group.group_id,
        category=group.category,
        label=LABELS[ConflictCategory(group.category)],
        reason=group.reason,
        subsidiary_id=group.subsidiary_id,
        erp_instance_id=group.erp_instance_id,
        order_count=group.order_count,
        conflict_ids=group.conflict_ids,
        severity=group.severity.value,
        opened_at=group.opened_at.isoformat(),
        sla_due_at=group.sla_due_at.isoformat(),
        owner=group.owner,
        waiting_for_approval=any(c in pending for c in group.conflict_ids),
        conflicts=[_conflict_to_gql(c) for c in group.conflicts],
    )


def _conflict_outcome_to_gql(outcome: ConflictActionOutcome) -> ConflictActionOutcomeType:
    return ConflictActionOutcomeType(
        conflict_id=outcome.conflict_id, status=outcome.status.value, error=outcome.error
    )


def _dead_letter_to_gql(dl: DeadLetter) -> DeadLetterType:
    return DeadLetterType(
        id=dl.id,
        source=dl.source,
        event_id=dl.event_id,
        event_type=dl.event_type,
        stream_id=dl.stream_id,
        reason=dl.reason,
        description=dl.description,
        delivery_count=dl.delivery_count,
        enqueued_at=dl.enqueued_at.isoformat(),
        dead_lettered_at=dl.dead_lettered_at.isoformat(),
    )


def _cluster_to_gql(cluster: DeadLetterCluster) -> DeadLetterClusterType:
    return DeadLetterClusterType(
        cluster_id=cluster.cluster_id,
        label=cluster.label,
        verdict=cluster.verdict.value,
        member_ids=list(cluster.member_ids),
        verdict_source=cluster.verdict_source,
    )


def _outcome_to_gql(outcome: DeadLetterActionOutcome) -> DeadLetterActionOutcomeType:
    return DeadLetterActionOutcomeType(
        dead_letter_id=outcome.dead_letter_id,
        status=outcome.status.value,
        error=outcome.error,
    )


def _health_point_to_gql(point: HealthPoint) -> HealthPointType:
    return HealthPointType(
        timestamp=point.timestamp.isoformat(),
        error_count=point.error_count,
        total_count=point.total_count,
    )


def _investigation_to_gql(investigation: Investigation) -> InvestigationType:
    return InvestigationType(
        available=investigation.available, explanation=investigation.explanation
    )


def _history_record_to_gql(record: ResendPurgeRecord) -> ResendPurgeRecordType:
    return ResendPurgeRecordType(
        record_id=record.record_id,
        dead_letter_id=record.dead_letter_id,
        source=record.source,
        event_type=record.event_type,
        action=record.action.value,
        performed_by=record.performed_by,
        performed_at=record.performed_at.isoformat(),
        verdict_at_time=record.verdict_at_time.value if record.verdict_at_time else None,
        bulk=record.bulk,
    )


def endpoint_to_gql(
    endpoint: WebhookEndpoint, deliveries: list[WebhookDelivery]
) -> WebhookEndpointType:
    """`deliveries` is every delivery for this endpoint's tenant (callers already have
    that list per-tenant, not per-endpoint) — filtered here to this one endpoint_id.

    `failing` looks only at the *latest* delivery, not at history: an endpoint that once
    exhausted retries and later delivered fine is not "failing" forever — this is current
    health, not a lifetime record."""
    mine = [d for d in deliveries if d.endpoint_id == endpoint.endpoint_id]
    queued = sum(1 for d in mine if d.status is DeliveryStatus.RETRYING)
    latest = max(mine, key=lambda d: d.occurred_at, default=None)
    failing = queued > 0 or (latest is not None and latest.status is DeliveryStatus.FAILED)
    return WebhookEndpointType(
        endpoint_id=str(endpoint.endpoint_id),
        name=endpoint.name,
        url=endpoint.url,
        event_types=list(endpoint.event_types) if endpoint.event_types is not None else None,
        is_active=endpoint.is_active,
        auth_type=endpoint.auth_type.value,
        failing=failing,
        queued=queued,
        last_response=latest.last_response if latest is not None else None,
    )


def _reseller_to_gql(reseller: Reseller, endpoints: WebhookEndpointRepository) -> ResellerType:
    return ResellerType(
        tenant_id=str(reseller.tenant_id),
        name=reseller.name,
        webhook_urls=[e.url for e in endpoints.list_by_tenant(reseller.tenant_id)],
        status=reseller.status,
        contact_email=reseller.contact_email,
    )


def _held_order_counts(ctx: GraphQLContext) -> dict[str, int]:
    """Open/in-review conflicts, joined by `order_id` to the order's subsidiary (conflicts
    carry no subsidiary of their own) — one pass over both lists, reused across every row
    of one `subsidiaries` query rather than redone per subsidiary."""
    subsidiary_by_order = {
        v.order_id: v.parties.subsidiary_id for v in ctx.container.projections.list_operator_views()
    }
    counts: dict[str, int] = {}
    for conflict in ctx.container.conflicts.list():
        if conflict.status not in OPEN_STATUSES:
            continue
        subsidiary_id = subsidiary_by_order.get(conflict.order_id)
        if subsidiary_id:
            counts[subsidiary_id] = counts.get(subsidiary_id, 0) + 1
    return counts


def _pending_moves(ctx: GraphQLContext) -> dict[str, ApprovalRequest]:
    return {
        r.subject_id: r
        for r in ctx.container.approvals.list(kind="subsidiary_move", status=ApprovalStatus.PENDING)
    }


def _company_to_gql(
    ctx: GraphQLContext,
    company: Subsidiary,
    held_counts: dict[str, int] | None = None,
    pending_moves: dict[str, ApprovalRequest] | None = None,
) -> SubsidiaryType:
    held_counts = _held_order_counts(ctx) if held_counts is None else held_counts
    pending_moves = _pending_moves(ctx) if pending_moves is None else pending_moves

    erp_instance_id = ctx.container.quote_service.get_erp_route(company.subsidiary_id)
    erp_instance = (
        ctx.container.erp_instances.get(ErpInstanceId(erp_instance_id))
        if erp_instance_id is not None
        else None
    )
    # "paused": nothing pauses a subsidiary directly — only `pauseErpInstance` pauses the
    # connection it routes through (BE-09 ticket text). "waiting": the connection can't
    # take orders for some other reason; not raised again for a paused one, since that's
    # already shown via `status`.
    health = erp_instance.health if erp_instance is not None else None
    status = "paused" if health == "paused" else "receiving"
    problems: list[SubsidiaryProblemType] = []
    held = held_counts.get(company.subsidiary_id, 0)
    if held:
        problems.append(SubsidiaryProblemType(kind="held", count=held))
    if health in ("cant_sign_in", "unreachable", "not_live"):
        problems.append(SubsidiaryProblemType(kind="waiting"))

    pending = pending_moves.get(company.subsidiary_id)
    return SubsidiaryType(
        subsidiary_id=company.subsidiary_id,
        name=company.name,
        country=company.country,
        language=company.language,
        time_zone=company.time_zone,
        currency=company.currency,
        location=(
            LocationType(id=company.location_id, name=company.location_name)
            if company.location_id is not None
            else None
        ),
        status=status,
        problems=problems,
        erp_route=(
            ErpRouteType(
                erp_instance_id=erp_instance_id,
                erp_company_id=ctx.container.quote_service.get_erp_company_id(
                    company.subsidiary_id
                ),
            )
            if erp_instance_id is not None
            else None
        ),
        pending_request=_approval_to_gql(pending) if pending is not None else None,
    )


def _approval_to_gql(request: ApprovalRequest) -> ApprovalRequestType:
    return ApprovalRequestType(
        approval_id=request.approval_id,
        kind=request.kind,
        subject_id=request.subject_id,
        payload=dict(request.payload),
        status=request.status.value,
        requested_by=request.requested_by,
        requested_at=request.requested_at,
        decided_by=request.decided_by,
        decided_at=request.decided_at,
        note=request.note,
    )


def _open_draft_approval(ctx: GraphQLContext, erp_type: str, result, requested_by: str) -> None:
    """Opens a PENDING `erp_type_draft` approval for a just-saved version (BE-01) — called
    from both `saveTypeDocumentDraft` and `applyFieldMappingChatChange`, the two paths
    that write a new draft version. A failed save (`result.saved` false — `syntax`/`schema`
    check failed) persisted nothing, so there is nothing to approve."""
    if result.saved:
        ctx.container.approvals.request(
            "erp_type_draft", erp_type, {"version": str(result.view.version)}, requested_by
        )


def _open_override_draft_approval(
    ctx: GraphQLContext, erp_instance_id: str, version: int, requested_by: str
) -> None:
    """Opens a PENDING `connection_override` approval for a just-saved override version
    (BE-21/BE-26) — the same pattern `_open_draft_approval` above uses for
    `erp_type_draft`, called from both `saveConnectionOverrideDraft` and
    `applyConnectionFieldOverride`. Unlike that one, there's no failed-save case to guard
    against here: both callers raise before reaching this, never return with nothing
    persisted."""
    ctx.container.approvals.request(
        "connection_override", erp_instance_id, {"version": str(version)}, requested_by
    )


def _mapping_job_to_gql(job: MappingJob) -> MappingJobType:
    return MappingJobType(
        job_id=job.job_id,
        erp_name=job.erp_name,
        status=job.status.value,
        mapping=[
            MappingEntryType(
                erp_field=e.erp_field,
                canonical_field=e.canonical_field,
                sample_data=e.sample_data,
                confidence=e.confidence,
            )
            for e in (job.result or [])
        ],
        error=job.error,
        adapter_run_id=job.adapter_run_id,
        created_at=job.created_at.isoformat(),
        schema_name=job.schema_name,
        sample_files=list(job.sample_exports),
    )


def _probe_sample_to_gql(sample: ProbeSample) -> ProbeSampleType:
    return ProbeSampleType(label=sample.label, text=sample.text, error=sample.error)


def _sample_requests_from_input(requests: list[SampleRequestInput]) -> list[SampleRequestSpec]:
    return [
        SampleRequestSpec(
            label=r.label, method=r.method, path=r.path, query_params=dict(r.query_params)
        )
        for r in requests
    ]


def _suggested_request_to_gql(suggestion: SuggestedSampleRequest) -> SuggestedRequestType:
    return SuggestedRequestType(
        label=suggestion.label, method=suggestion.method, path=suggestion.path
    )


def _adapter_run_to_gql(run: AdapterRunResult) -> AdapterRunType:
    return AdapterRunType(status=run.status, branch=run.branch, pr_url=run.pr_url, error=run.error)


def _user_to_gql(user: AdminUser) -> UserType:
    return UserType(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role,
    )


def _require_user_admin(ctx: GraphQLContext) -> Any:
    if ctx.container.user_admin is None:
        raise Exception(
            "User management isn't available: Keycloak's admin-api client secret isn't configured."
        )
    return ctx.container.user_admin


# --- BE-08: ERP type document ---


def _check_to_gql(check: DocumentCheck) -> DocumentCheckType:
    return DocumentCheckType(id=check.id, label=check.label, state=check.state, detail=check.detail)


def _document_view_to_gql(view: DocumentServiceView) -> DocumentViewType:
    return DocumentViewType(
        erp_type=view.erp_type,
        version=view.version,
        status=view.status,
        text=view.text,
        changed_lines=view.changed_lines,
        changes=view.changes,
        checks=[_check_to_gql(c) for c in view.checks],
        merged_connection_id=view.merged_connection_id,
        merged_text=view.merged_text,
        merged_changed_lines=view.merged_changed_lines,
    )


def _field_mapping_to_gql(
    field: FieldMapping, *, connection_id: str | None, replaces: str | None
) -> FieldMappingType:
    return FieldMappingType(
        id=field.id,
        direction=field.direction,
        target=field.target,
        technical_name=field.technical_name,
        transform=field.transform,
        rule=field.rule,
        missing=field.missing.model_dump() if field.missing else None,
        examples=[e.model_dump() for e in field.examples],
        connection_id=connection_id,
        replaces=replaces,
    )


def _merged_field_to_gql(row: MergedFieldMapping) -> FieldMappingType:
    return _field_mapping_to_gql(row.field, connection_id=row.connection_id, replaces=row.replaces)


def _chat_proposal_to_gql(reply: ChatProposalReply, *, base_version: int) -> ChatProposalReplyType:
    change = reply.change
    return ChatProposalReplyType(
        change=(
            ProposedFieldChangeType(
                field_id=change.field_id,
                target=change.target,
                old_transform=change.old_transform,
                old_rule=change.old_rule,
                new_transform=change.new_transform,
                new_rule=change.new_rule,
                why=change.why,
                confidence=change.confidence,
            )
            if change is not None
            else None
        ),
        clarification=reply.clarification,
        base_version=base_version,
    )


def _overridable_fields(rows: list[MergedFieldMapping]) -> list[OverridableField]:
    """`send`-direction merged rows, each keyed by what `field_overrides` must use to
    replace it for this connection (BE-02) — see `OverridableField`'s own docstring."""
    from src.modules.integration.erp.type_document.domain.connection_override_proposal import (
        OverridableField,
    )

    return [
        OverridableField(key=row.replaces or row.field.id, field=row.field)
        for row in rows
        if row.field.direction == "send"
    ]


def _connection_override_reply_to_gql(
    reply: ConnectionOverrideReply,
    *,
    base_token: str | None,
    overrides_live_change: bool,
    example_checks: list[ExampleRun],
) -> ConnectionOverrideReplyType:
    change = reply.change
    return ConnectionOverrideReplyType(
        change=(
            ProposedFieldOverrideType(
                field_key=change.field_key,
                target=change.target,
                old_transform=change.old_transform,
                old_rule=change.old_rule,
                new_transform=change.new_transform,
                new_rule=change.new_rule,
                why=change.why,
                confidence=change.confidence,
            )
            if change is not None
            else None
        ),
        clarification=reply.clarification,
        base_token=base_token,
        overrides_live_change=overrides_live_change,
        example_checks=[
            OverrideExampleCheckType(
                label=f"Saved example {run.example_id} still gives the expected result",
                passed=run.passed,
            )
            for run in example_checks
        ],
    )


def _status_rule_to_gql(rule: StatusRuleSpec) -> StatusRuleType:
    return StatusRuleType(id=rule.id, name=rule.name, when=rule.when, then=rule.then, why=rule.why)


def _error_rule_to_gql(rule) -> ErrorRuleType:
    return ErrorRuleType(
        id=rule.id,
        match=rule.match.model_dump(),
        action=rule.action,
        reseller_message=rule.reseller_message,
        silent_note=rule.silent_note,
        built_in=rule.built_in,
    )


def _retry_policy_to_gql(retry) -> RetryPolicyType:
    return RetryPolicyType(
        schedule_minutes=retry.schedule_minutes,
        then_every_minutes=retry.then_every_minutes,
        give_up_after_hours=retry.give_up_after_hours,
        message_path=retry.message_path,
    )


# ---------- BE-18: Connect wizard dry run + Request Tester ----------

# No real connection exists yet for a Connect wizard draft (BE-18 AC1) — `dryRunConnectionDraft`
# checks the *shape* of the mapping against this fixed sample order, never the operator's own
# data (which the frontend-only draft never sends to the backend anyway — see `ConnectionDraft`,
# never persisted server-side before go-live).
# A connection with no real order yet (the common case right after Connect wizard setup)
# would otherwise be untestable in the Request Tester — offered as a selectable "order"
# whenever an erp_type has no real one, reusing the same fixed sample the dry run uses.
SAMPLE_ORDER_ID = "sample"

_SAMPLE_DRY_RUN_ORDER: dict[str, Any] = {
    "order_id": "SAMPLE-0001",
    "client_reference": "SAMPLE-0001",
    "erp_customer_id": "1000",
    "partner_id": "1000",
    # Deliberately absent: a sample order was never really sent, so it has no real
    # erp_order_id — previewing fetch_status/cancel/etc. on it should show the honest
    # "missing" placeholder, not a made-up value a live cancel could act on.
    "ship_to": "123 Sample Street",
    "lines": [
        {
            "line_id": "1",
            "product_key": "SAMPLE-SKU",
            "quantity": 2,
            "unit_of_measure": "EACH",
            "unit_price": {"amount": "100.00", "currency": "USD"},
            "tax_rates": [],
        }
    ],
}


def _dry_run_result_to_gql(result) -> DryRunResultType:
    request = ""
    if result.step is not None:
        request = f"{result.step.method} {result.step.url}".strip() or result.step.step_name
    return DryRunResultType(
        checks=[DryRunCheckType(label=c.label, outcome=c.outcome) for c in result.checks],
        receives=[DryRunReceiveType(label=f.path, value=f.value) for f in result.fields],
        request=request,
    )


def _order_payload_for(ctx: GraphQLContext, order_id: str) -> dict[str, Any] | None:
    """The real order's payload, or the fixed sample order when `order_id` is the
    Tester's "no real orders yet" placeholder (`SAMPLE_ORDER_ID`)."""
    if order_id == SAMPLE_ORDER_ID:
        return _SAMPLE_DRY_RUN_ORDER
    return OrderReaderAdapter(
        ctx.container.projections, TenancyCustomerDirectory(ctx.container.bindings)
    ).read_payload(OrderId(order_id))


# BE-18 judgment call: the engine's own `OperationName`s have no human label/description —
# a plain, fixed table covering the 8 operations `ConfigEngineAdapter.list_operations` can
# ever return, falling back to a title-cased operation id for anything unforeseen.
_OPERATION_META: dict[str, tuple[str, str]] = {
    "find_existing": ("Look for the order", "Before sending, to avoid duplicates"),
    "submit": ("Submit the order", "When the operator confirms the order"),
    "fetch_status": ("Check status", "To pick up ERP-side status changes"),
    "fetch_shipments": ("Fetch shipments", "To pick up ERP-side shipment updates"),
    "fetch_invoices": ("Fetch invoices", "To pick up ERP-side invoice updates"),
    "fetch_partner_orders": (
        "List the partner's orders",
        "When discovering orders already in the ERP",
    ),
    "cancel": ("Cancel the order", "When the operator cancels"),
    "test_connection": ("Test the connection", "When checking sign-in and reachability"),
    "fetch_order": ("Fetch one order", "When looking up one order's detail"),
}


def _operation_to_gql(operation: str, method: str, writes: bool) -> TesterOperationType:
    name, when = _OPERATION_META.get(operation, (operation.replace("_", " ").capitalize(), ""))
    return TesterOperationType(id=operation, method=method, name=name, when=when, writes=writes)


# BE-18 judgment call: the engine tags every field/URL segment with one of 4 origin
# categories (matching the UI's own fixed `RequestOrigin` enum), not per-field free text
# like the POC's fixture data has — a fixed description per category stands in for it.
_ORIGIN_DESCRIPTIONS: dict[str, str] = {
    "connection": "This connection's own setting",
    "setup": "This ERP type's request shape",
    "order": "The order being sent",
    "secret": "This connection's sign-in",
}


def _url_segment_to_gql(segment) -> UrlSegmentType:
    return UrlSegmentType(
        text=segment.text, origin=segment.origin, from_=_ORIGIN_DESCRIPTIONS[segment.origin]
    )


def _field_to_part_gql(field_: Any) -> RequestPartType:
    return RequestPartType(
        name=field_.path, value=field_.value, comes_from=_ORIGIN_DESCRIPTIONS[field_.origin]
    )


def _prepared_request_to_gql(
    operation: TesterOperationType, step_preview, *, needs_auth: bool
) -> PreparedRequestType:
    sign_in = (
        "Signs in with this connection's own credentials."
        if needs_auth
        else "No sign-in needed for this request."
    )
    # The real nested body/args (`StepPreview.body`), not a flat `{path: value}` map — a
    # "Copy as cURL" built from the flat map would send something no real server accepts.
    body = json.dumps(step_preview.body, indent=2) if step_preview.body is not None else None
    return PreparedRequestType(
        operation=operation,
        url=[_url_segment_to_gql(s) for s in step_preview.url_segments],
        sign_in=sign_in,
        parts_title="Fields sent" if operation.writes else "Fields read",
        parts=[_field_to_part_gql(f) for f in step_preview.fields],
        headers=[_field_to_part_gql(h) for h in step_preview.headers],
        body=body,
    )


class _RecordingHttpSender:
    """Wraps the real `HttpSender` for exactly one Request Tester "live" run (BE-18 AC2),
    recording what came back — never the adapter's own shared sender, so a tester run is
    observable without mutating/racing concurrent real delivery traffic (see
    `ConfigEngineAdapter`'s optional `sender`/`jsonrpc` kwargs)."""

    def __init__(self, inner: RestHttpSender) -> None:
        self._inner = inner
        self.status: int | None = None
        self.body: Any = None
        self.duration_ms: int | None = None

    def send(self, **kwargs: Any) -> Any:
        start = time.monotonic()
        try:
            response = self._inner.send(**kwargs)
        finally:
            self.duration_ms = int((time.monotonic() - start) * 1000)
        self.status = response.status
        self.body = response.body
        return response


class _RecordingJsonRpcSender:
    """JSON-RPC counterpart to `_RecordingHttpSender` — no HTTP status to record (Odoo's
    own JSON-RPC envelope is always 200), only the body and the timing."""

    def __init__(self, inner: OdooJsonRpcSender) -> None:
        self._inner = inner
        self.body: Any = None
        self.duration_ms: int | None = None

    def call(self, **kwargs: Any) -> Any:
        start = time.monotonic()
        try:
            result = self._inner.call(**kwargs)
        finally:
            self.duration_ms = int((time.monotonic() - start) * 1000)
        self.body = result
        return result


def _run_result_to_gql(
    mode: str,
    value: Any,
    sender: _RecordingHttpSender,
    jsonrpc: _RecordingJsonRpcSender,
    *,
    error: str | None = None,
) -> RunResultType:
    status = sender.status  # None for a JSON_RPC call — there is no HTTP status to show
    duration = sender.duration_ms if sender.duration_ms is not None else jsonrpc.duration_ms
    values = (
        [
            ResponseValueType(
                key=k, value=v if isinstance(v, str) else json.dumps(v), used_for=None
            )
            for k, v in value.items()
        ]
        if isinstance(value, dict)
        else []
    )
    return RunResultType(
        mode=mode,
        http_status=status,
        duration_ms=duration,
        saved_at=None,
        values=values,
        understood=[],
        raw=json.dumps(value, default=str, indent=2),
        error=error,
    )


@strawberry.type
class Query:
    @strawberry.field
    def order(self, info: Info[GraphQLContext, None], order_id: str) -> OperatorOrder | None:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        view = ctx.container.projections.get_operator_view(order_id)
        if view is None:
            return None
        return _order_to_gql(
            ctx,
            view,
            open_conflict_order_ids=_open_conflict_order_ids(ctx),
            failed_delivery_order_ids=_failed_delivery_order_ids(ctx),
        )

    @strawberry.field
    def orders(self, info: Info[GraphQLContext, None]) -> list[OperatorOrder]:
        """Every order, across every tenant — operator debugging/visibility, never
        reseller-reachable (the reseller schema's `orders` stays tenant-scoped). Unfiltered
        and unpaginated on purpose: other callers (e.g. Conflicts' order lookup) rely on
        the full list. See `orderPage` (BE-07) for the admin Orders list's own filtered,
        paginated read."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        open_conflicts = _open_conflict_order_ids(ctx)
        failed_deliveries = _failed_delivery_order_ids(ctx)
        return [
            _order_to_gql(
                ctx,
                v,
                open_conflict_order_ids=open_conflicts,
                failed_delivery_order_ids=failed_deliveries,
            )
            for v in ctx.container.projections.list_operator_views()
        ]

    @strawberry.field
    def order_page(
        self, info: Info[GraphQLContext, None], filter: OrderFilterInput | None = None
    ) -> OrderPageType:
        """BE-07: the admin Orders list's own query — server-side filter + pagination,
        matching `ui/src/data/orders/types.ts`'s `OrderFilter`/`OrderPage`. Filters views
        down to the page before building any `OperatorOrder` (lines/parties/etc.), so a
        tenant with real order volume never pays to convert a row it won't return."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        f = filter or OrderFilterInput()
        open_conflicts = _open_conflict_order_ids(ctx)
        failed_deliveries = _failed_delivery_order_ids(ctx)
        resellers_by_tenant = {str(r.tenant_id): r.name for r in ctx.container.resellers.list_all()}
        matched: list[OperatorOrderView] = []
        for view in ctx.container.projections.list_operator_views():
            display_status = _display_status(view.status, view.order_id in open_conflicts)
            has_problem = _has_problem(display_status, view.order_id in failed_deliveries)
            reseller_name = resellers_by_tenant.get(view.tenant_id, view.tenant_id)
            if _order_matches_filter(view, display_status, has_problem, reseller_name, f):
                matched.append(view)
        # Newest first; order_id as a tiebreak so two orders with the same receivedAt (or
        # neither having a timeline yet) sort the same way on every page, not just the
        # first — otherwise a page boundary could show the same order twice or skip one.
        matched.sort(
            key=lambda v: (v.timeline[0].occurred_at if v.timeline else "", v.order_id),
            reverse=True,
        )
        total = len(matched)
        pages = max(1, -(-total // _ORDER_PAGE_SIZE))
        page = min(max(1, f.page), pages)
        start = (page - 1) * _ORDER_PAGE_SIZE
        items = [
            _order_to_gql(
                ctx,
                v,
                open_conflict_order_ids=open_conflicts,
                failed_delivery_order_ids=failed_deliveries,
            )
            for v in matched[start : start + _ORDER_PAGE_SIZE]
        ]
        return OrderPageType(items=items, total=total, page=page, page_size=_ORDER_PAGE_SIZE)

    @strawberry.field
    def order_events(self, info: Info[GraphQLContext, None], order_id: str) -> list[OrderEventType]:
        """The raw event stream for one order, in order — the event-sourcing/developer
        view. Reads `events` directly, not a projection."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        events = ctx.container.event_store.load(order_id)
        return [
            OrderEventType(
                event_type=e.event_type,
                version=e.version,
                occurred_at=e.occurred_at.isoformat(),
                correlation_id=e.correlation_id,
                payload=dict(e.payload),
            )
            for e in events
        ]

    @strawberry.field
    def notifications(self, info: Info[GraphQLContext, None]) -> list[NotificationType]:
        """Every webhook sent to a reseller, across every reseller."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [
            NotificationType(
                delivery_id=d.delivery_id,
                tenant_id=str(d.tenant_id),
                endpoint_id=str(d.endpoint_id),
                order_id=d.order_id,
                event_type=d.event_type,
                occurred_at=d.occurred_at.isoformat(),
                status=d.status.value,
                attempts=d.attempts,
                last_response=d.last_response,
            )
            for d in ctx.container.webhook_deliveries.list_all()
        ]

    @strawberry.field
    def webhook_endpoints(
        self, info: Info[GraphQLContext, None], tenant_id: str
    ) -> list[WebhookEndpointType]:
        """Every webhook URL for one reseller, including paused ones."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        deliveries = ctx.container.webhook_deliveries.list_by_tenant(TenantId(tenant_id))
        return [
            endpoint_to_gql(e, deliveries)
            for e in ctx.container.webhook_endpoints.list_by_tenant(TenantId(tenant_id))
        ]

    @strawberry.field
    def order_conflicts(
        self, info: Info[GraphQLContext, None], status: str | None = None
    ) -> list[OrderConflictType]:
        """Failed or rejected deliveries, newest first. `status` filters to one state."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        wanted = ConflictStatus(status) if status else None
        return [_conflict_to_gql(c) for c in ctx.container.conflicts.list(wanted)]

    @strawberry.field
    def order_conflict(
        self, info: Info[GraphQLContext, None], conflict_id: str
    ) -> OrderConflictType | None:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        try:
            return _conflict_to_gql(ctx.container.conflicts.get(conflict_id))
        except ConflictNotFound:
            return None

    @strawberry.field
    def global_search(
        self, info: Info[GraphQLContext, None], query: str
    ) -> list[GlobalSearchResultType]:
        """BE-03: the top-nav "Search or ask" box's literal half — ranked exact/fuzzy
        matches by name or id across orders, connections, subsidiaries, resellers and
        open conflicts, for the frontend to navigate straight to (FE-06). Scoped to
        literal search only; see the ticket's resolution notes for why "ask" (natural-
        language) is deliberately deferred rather than built as a fourth bespoke
        assistant pattern."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        matches = rank_matches(query, _global_search_candidates(ctx))
        return [
            GlobalSearchResultType(
                entity_type=m.entity_type, id=m.id, title=m.title, subtitle=m.subtitle
            )
            for m in matches
        ]

    @strawberry.field
    def conflict_groups(
        self, info: Info[GraphQLContext, None], status: str | None = None
    ) -> list[ConflictGroupType]:
        """Conflicts aggregated by shared cause (BE-06): one card per (category, cause,
        subsidiary, connection), soonest due first, with enough member detail to render
        it without a per-order follow-up query. `status` defaults to every open status
        (OPEN and IN_REVIEW); pass one status to group by it alone instead."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        conflict_service = ctx.container.conflicts
        if status:
            conflicts = conflict_service.list(ConflictStatus(status))
        else:
            conflicts = [c for c in conflict_service.list() if conflict_service.is_open(c)]
        owning = _owning_info(ctx)
        pending = _conflicts_pending_approval(ctx)
        groups = group_open_conflicts(conflicts, lambda order_id: owning.get(order_id, ("", "")))
        return [_conflict_group_to_gql(g, pending) for g in groups]

    @strawberry.field
    def open_conflict_count(self, info: Info[GraphQLContext, None]) -> int:
        """BE-35: the nav badge's count, real — same "open" definition `conflictGroups`
        itself uses, just the number alone (polled every 60s; no point shipping the full
        group list for this). 0 for a role that can't see conflicts at all, same as
        `pendingApprovalCount`'s own pattern, so a polled nav badge never has to branch on
        role itself."""
        ctx = info.context
        if not any(r in ctx.roles for r in BACK_OFFICE_ROLES):
            return 0
        conflict_service = ctx.container.conflicts
        return sum(1 for c in conflict_service.list() if conflict_service.is_open(c))

    @strawberry.field
    def resolved_conflict_groups(
        self, info: Info[GraphQLContext, None], since_days: int = 30
    ) -> list[ConflictGroupType]:
        """BE-22: the Resolved tab's history view. `conflictGroups` only ever aggregates
        *open* conflicts (BE-06's own acceptance criteria); once every conflict in a group
        is resolved or dismissed the group simply stops appearing there, leaving nothing
        for Resolved to show against the real backend. This is that missing query: the
        same cause-grouping (`group_open_conflicts` groups whatever list it's given, open
        or not) over conflicts already closed (RESOLVED or DISMISSED) within a trailing
        window, so the list never grows unbounded. A reporting/audit view only — every
        individual resolution is already recorded on the order's own history (BE-06);
        nothing here is a new source of truth."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        conflict_service = ctx.container.conflicts
        cutoff = datetime.now(UTC) - timedelta(days=since_days)
        conflicts = [
            c
            for c in conflict_service.list()
            if c.status in _CLOSED_STATUSES
            and c.resolved_at is not None
            and c.resolved_at >= cutoff
        ]
        owning = _owning_info(ctx)
        groups = group_open_conflicts(conflicts, lambda order_id: owning.get(order_id, ("", "")))
        return [_conflict_group_to_gql(g, {}) for g in groups]

    @strawberry.field
    def connection_incidents(
        self, info: Info[GraphQLContext, None]
    ) -> list[ConnectionIncidentType]:
        """Per ERP connection that can't sign in or can't be reached (BE-12's
        `ErpInstance.health`), how many open orders are blocked behind it (BE-06) — a
        join against open conflicts, never new per-instance state. A `paused` or
        `not_live` connection is a deliberate state, not reported here."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        owning = _owning_info(ctx)
        blocked: dict[str, set[str]] = {}
        for conflict in ctx.container.conflicts.list():
            if not ctx.container.conflicts.is_open(conflict):
                continue
            _subsidiary_id, erp_instance_id = owning.get(conflict.order_id, ("", ""))
            if erp_instance_id:
                blocked.setdefault(erp_instance_id, set()).add(conflict.order_id)
        incidents = []
        for instance in ctx.container.erp_instances.list_all():
            if instance.health not in ("cant_sign_in", "unreachable"):
                continue
            waiting_orders = len(blocked.get(str(instance.erp_instance_id), ()))
            if waiting_orders:
                incidents.append(
                    ConnectionIncidentType(
                        erp_instance_id=str(instance.erp_instance_id),
                        erp_instance_label=instance.label,
                        health=instance.health,
                        waiting_orders=waiting_orders,
                    )
                )
        return incidents

    @strawberry.field
    def conflict_severity_rules(self, info: Info[GraphQLContext, None]) -> list[SeverityRuleType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_rule_to_gql(r) for r in ctx.container.conflicts.severity_rules()]

    @strawberry.field
    def conflict_explanation(
        self, info: Info[GraphQLContext, None], conflict_id: str
    ) -> ConflictExplanationType:
        """An AI summary of one conflict, from its facts only. Never an error to the operator:
        when no summary can be given, the reason comes back instead."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        try:
            conflict = ctx.container.conflicts.get(conflict_id)
        except ConflictNotFound as e:
            raise Exception(f"no conflict {conflict_id}") from e
        reseller = ctx.container.resellers.get(TenantId(conflict.tenant_id))
        reseller_name = reseller.name if reseller else conflict.tenant_id
        try:
            text = ctx.container.conflict_explainer.explain(conflict, reseller_name)
        except ConflictExplanationUnavailable as e:
            return ConflictExplanationType(text=None, unavailable=str(e))
        except Exception:
            logger.exception("conflict summary failed for %s", conflict_id)
            return ConflictExplanationType(
                text=None,
                unavailable="The summary could not be written right now. Try again in a moment.",
            )
        return ConflictExplanationType(text=text, unavailable=None)

    @strawberry.field
    def dead_letters(self, info: Info[GraphQLContext, None]) -> list[DeadLetterType]:
        """Every currently dead-lettered message, read live from Service Bus (never
        stored here) — the full table behind Tab 2, independent of how Tab 1 groups it."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_dead_letter_to_gql(dl) for dl in ctx.container.dead_letters.list_dead_letters()]

    @strawberry.field
    def dead_letter_clusters(self, info: Info[GraphQLContext, None]) -> list[DeadLetterClusterType]:
        """Rule-based groupings with a verdict, recomputed on every call (see ADR-0024:
        cheap things run on the read path, not anything that calls a model)."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_cluster_to_gql(c) for c in ctx.container.dead_letters.clusters()]

    @strawberry.field
    def dead_letter_ai_clusters(
        self, info: Info[GraphQLContext, None]
    ) -> list[DeadLetterClusterType]:
        """Same shape as deadLetterClusters, but groups by likely meaning, not exact
        string match - a separate, lazy field the UI asks for after first paint, exactly
        like conflictExplanation. Falls back to the rule-based clusters on any failure or
        when no provider is configured; never an error to the operator."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_cluster_to_gql(c) for c in ctx.container.dead_letters.ai_clusters()]

    @strawberry.field
    def dead_letter_history(
        self, info: Info[GraphQLContext, None], limit: int = 100
    ) -> list[ResendPurgeRecordType]:
        """The audit trail: what was actually resent or purged, by whom, newest first."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_history_record_to_gql(r) for r in ctx.container.dead_letters.history(limit)]

    @strawberry.field
    def integration_health(self, info: Info[GraphQLContext, None]) -> list[HealthPointType]:
        """Recent API error-count signal (Azure Monitor, or a local stand-in), for the
        dead-letters page to plot alongside the burst timeline - its own independent
        read, correlated with dead-letter timing in the UI, not joined here."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_health_point_to_gql(p) for p in ctx.container.dead_letters.recent_error_rate()]

    @strawberry.field
    def integration_health_source(self, info: Info[GraphQLContext, None]) -> str:
        """Names where `integrationHealth` actually comes from - a real Azure Monitor
        workspace, or a local stand-in - so the UI never implies live data when it
        isn't."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return ctx.container.dead_letters.integration_health_source()

    @strawberry.field
    def investigate_dead_letter_cluster(
        self,
        info: Info[GraphQLContext, None],
        ids: list[str],
        label: str,
        verdict: str,
    ) -> InvestigationType:
        """A lazy, operator-initiated explanation for one cluster - like
        deadLetterAiClusters, a separate field the UI asks for only on an explicit
        "Investigate" click, never during first paint. Takes the explicit ids the
        operator is looking at, never a cluster id (same reasoning as resend/purge)."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        investigation = ctx.container.dead_letters.investigate(
            ids, label=label, verdict=ClusterVerdict(verdict)
        )
        return _investigation_to_gql(investigation)

    @strawberry.field
    def erp_instances(self, info: Info[GraphQLContext, None]) -> list[ErpInstanceType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        erp_instances = ctx.container.erp_instances.list_all()
        return [_erp_instance_to_gql(ctx, c) for c in erp_instances]

    @strawberry.field
    def connection_draft(
        self, info: Info[GraphQLContext, None], draft_id: str
    ) -> ConnectionDraftType | None:
        """BE-05: resumes an in-progress Connect wizard setup — `null` (not an error) for
        a draft id that doesn't exist, same shape as `subsidiary`'s own "not found" answer;
        the frontend turns that into its own `NotFoundError`."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        draft = ctx.container.connection_drafts.get(draft_id)
        return _connection_draft_to_gql(draft) if draft is not None else None

    @strawberry.field
    def bindings(self, info: Info[GraphQLContext, None]) -> list[BindingType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_binding_to_gql(b) for b in ctx.container.bindings.list_all()]

    @strawberry.field
    def resellers(self, info: Info[GraphQLContext, None]) -> list[ResellerType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [
            _reseller_to_gql(r, ctx.container.webhook_endpoints)
            for r in ctx.container.resellers.list_all()
        ]

    @strawberry.field
    def subsidiaries(self, info: Info[GraphQLContext, None]) -> list[SubsidiaryType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        held_counts = _held_order_counts(ctx)
        pending_moves = _pending_moves(ctx)
        return [
            _company_to_gql(ctx, c, held_counts, pending_moves)
            for c in ctx.container.quote_service.list_subsidiaries()
        ]

    @strawberry.field
    def subsidiary(
        self, info: Info[GraphQLContext, None], subsidiary_id: str
    ) -> SubsidiaryType | None:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        company = ctx.container.quote_service.get_subsidiary(subsidiary_id)
        return _company_to_gql(ctx, company) if company is not None else None

    @strawberry.field
    def erp_instance_companies(
        self, info: Info[GraphQLContext, None], erp_instance_id: str
    ) -> list[ErpCompanyType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        owner_id = ctx.container.quote_service.erp_instance_owner(erp_instance_id)
        if owner_id is None:
            return []
        owner = ctx.container.quote_service.get_subsidiary(owner_id)
        if owner is None:
            return []
        return [
            ErpCompanyType(
                id=ctx.container.quote_service.get_erp_company_id(owner_id),
                channel=None,
                division=None,
                used_by_subsidiary_id=owner.subsidiary_id,
                used_by_subsidiary_name=owner.name,
            )
        ]

    @strawberry.field
    def subsidiary_reseller_usage(
        self, info: Info[GraphQLContext, None], subsidiary_id: str, top: int = 3
    ) -> SubsidiaryResellerUsageType:
        """Every reseller that has ordered through this subsidiary, most orders in the
        last 30 days first. `erpCustomerId` comes from that reseller's binding on the
        subsidiary's own erp_instance, if any — null (not "0") means no binding, so orders
        are held, not merely quiet."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        erp_instance_id = ctx.container.quote_service.get_erp_route(subsidiary_id)
        bindings_by_tenant = {
            b.tenant_id: b.erp_customer_id
            for b in ctx.container.bindings.list_all()
            if str(b.erp_instance_id) == erp_instance_id
        }
        orders = [
            o
            for o in ctx.container.projections.list_operator_views()
            if o.parties.subsidiary_id == subsidiary_id
        ]
        cutoff = datetime.now(UTC) - timedelta(days=30)
        resellers_by_tenant = {str(r.tenant_id): r.name for r in ctx.container.resellers.list_all()}
        counts_30d: dict[str, int] = {}
        seen_tenants: set[str] = set()
        for o in orders:
            seen_tenants.add(o.tenant_id)
            started = o.timeline[0].occurred_at if o.timeline else None
            if started is None:
                continue
            try:
                occurred = datetime.fromisoformat(started)
            except ValueError:
                continue
            if occurred.tzinfo is None:
                occurred = occurred.replace(tzinfo=UTC)
            if occurred >= cutoff:
                counts_30d[o.tenant_id] = counts_30d.get(o.tenant_id, 0) + 1
        entries = [
            ResellerUsageEntryType(
                tenant_id=tenant_id,
                reseller_name=resellers_by_tenant.get(tenant_id, tenant_id),
                erp_customer_id=bindings_by_tenant.get(tenant_id),
                orders_30_days=counts_30d.get(tenant_id, 0),
            )
            for tenant_id in seen_tenants
        ]
        entries.sort(key=lambda e: e.orders_30_days, reverse=True)
        return SubsidiaryResellerUsageType(total=len(entries), top=entries[: max(top, 0)])

    @strawberry.field
    def erp_route(
        self, info: Info[GraphQLContext, None], subsidiary_id: str
    ) -> ErpRouteType | None:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        erp_instance_id = ctx.container.quote_service.get_erp_route(subsidiary_id)
        if erp_instance_id is None:
            return None
        return ErpRouteType(
            erp_instance_id=erp_instance_id,
            erp_company_id=ctx.container.quote_service.get_erp_company_id(subsidiary_id),
        )

    @strawberry.field
    def quotes(self, info: Info[GraphQLContext, None]) -> list[QuoteType]:
        """Every quote issued, across every reseller — ISSUED ones are open for
        `submitOrder`; ACCEPTED ones already have an order against them."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_quote_to_gql(q) for q in ctx.container.quote_service.list_quotes()]

    # --- ERP field-mapping proposer ---
    @strawberry.field
    def canonical_schemas(self, info: Info[GraphQLContext, None]) -> list[CanonicalSchemaType]:
        """The registered canonical field lists a mapping can be proposed against."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        service = ctx.container.mapping_service
        return [
            CanonicalSchemaType(name=name, field_count=service.field_count(name))
            for name in service.list_schemas()
        ]

    @strawberry.field
    def canonical_order_schema(self, info: Info[GraphQLContext, None]) -> str:
        """The "our order fields" CSV an operator used to have to type by hand — derived
        live from the real adapter contract (`ErpPartnerOrder` et al. in
        `integration.erp`). Add a field there and it's here on the next request; no
        file to maintain, no button to press."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return build_canonical_order_fields_csv()

    @strawberry.field
    def mapping_jobs(self, info: Info[GraphQLContext, None]) -> list[MappingJobType]:
        """Every proposal, newest first. Several ERPs can be in flight at once."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [_mapping_job_to_gql(job) for job in ctx.container.mapping_service.list_jobs()]

    @strawberry.field
    def erp_types(self, info: Info[GraphQLContext, None]) -> list[ErpTypeType]:
        """The ERP types the add-erp_instance form can build, with their fields in plain
        language. Lives in code (domain/erp_catalog.py), not the database."""
        info.context.require_role(*BACK_OFFICE_ROLES)
        return [
            ErpTypeType(
                code=spec.code,
                name=spec.name,
                auth_type=spec.auth_type,
                fields=[
                    ErpFieldType(
                        key=f.key, label=f.label, hint=f.hint, target=f.target, secret=f.secret
                    )
                    for f in spec.fields
                ],
            )
            for spec in ERP_CATALOG
        ]

    @strawberry.field
    def mappable_erp_instances(self, info: Info[GraphQLContext, None]) -> list[ErpInstanceType]:
        """What the Mapping page's erp_instance picker offers (ADR-0021/0022): erp_instances
        whose `erp_type` has no adapter yet and no mapping job already in flight or
        approved for it."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [
            _erp_instance_to_gql(ctx, c)
            for c in ctx.container.mapping_service.eligible_erp_instances()
        ]

    @strawberry.field
    def mapping_job(self, info: Info[GraphQLContext, None], job_id: str) -> MappingJobType | None:
        """Poll a submitted proposal job. `status` goes PENDING -> PROCESSING -> DONE /
        FAILED; `mapping` is populated once DONE."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        job = ctx.container.mapping_service.get_job(job_id)
        return _mapping_job_to_gql(job) if job is not None else None

    @strawberry.field
    def adapter_run(self, info: Info[GraphQLContext, None], job_id: str) -> AdapterRunType | None:
        """Poll the adapter-codegen run started by `approveMapping`. Null until approved."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        try:
            run = ctx.container.mapping_service.get_adapter_run(job_id)
        except MappingJobNotFound as e:
            raise Exception(f"mapping job not found: {e}") from e
        return _adapter_run_to_gql(run) if run is not None else None

    # --- BE-08: ERP type document (Field Mapping / Status Rules / Error Handling) ---
    @strawberry.field
    def type_document(
        self, info: Info[GraphQLContext, None], erp_type: str, connection_id: str | None = None
    ) -> DocumentViewType:
        """The draft-if-one-exists-else-live document for this erp_type, as text, with its
        diff since the previous version and the named checks. `connectionId`, if given,
        also fills `merged*` — that connection's own changes over the LIVE document only
        (a draft isn't running anywhere yet)."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return _document_view_to_gql(
            ctx.container.type_document_service.get_document_view(erp_type, connection_id)
        )

    @strawberry.field
    def field_mappings(
        self, info: Info[GraphQLContext, None], erp_type: str, connection_id: str | None = None
    ) -> list[FieldMappingType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        rows = ctx.container.type_document_service.get_merged_fields(erp_type, connection_id)
        return [_merged_field_to_gql(row) for row in rows]

    @strawberry.field
    def status_rule_set(
        self, info: Info[GraphQLContext, None], erp_type: str, connection_id: str | None = None
    ) -> list[StatusRuleType]:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        rules = ctx.container.type_document_service.get_merged_status_rules(erp_type, connection_id)
        return [_status_rule_to_gql(r) for r in rules]

    @strawberry.field
    def error_settings(self, info: Info[GraphQLContext, None], erp_type: str) -> ErrorSettingsType:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        rules, retry = ctx.container.type_document_service.get_error_settings(erp_type)
        return ErrorSettingsType(
            erp_type=erp_type,
            rules=[_error_rule_to_gql(r) for r in rules],
            retry=_retry_policy_to_gql(retry),
        )

    @strawberry.field
    def run_field_mapping_test(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        field_id: str,
        inputs: JSON,
        connection_id: str | None = None,
    ) -> FieldTestResultType:
        """The Live Test calculator: runs `fieldId`'s stored rule against ad-hoc typed
        `inputs`, through the same `mapping.py` path real delivery uses."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        result = ctx.container.type_document_service.run_live_test(
            erp_type, connection_id, field_id, dict(inputs)
        )
        return FieldTestResultType(value=result.value, error=result.error)

    @strawberry.field
    def run_saved_example(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        field_id: str,
        example_id: str,
        connection_id: str | None = None,
    ) -> ExampleRunType:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        try:
            run = ctx.container.type_document_service.run_saved_example(
                erp_type, connection_id, field_id, example_id
            )
        except TypeDocumentNotFound as e:
            raise Exception(str(e)) from e
        return ExampleRunType(example_id=run.example_id, actual=run.actual, passed=run.passed)

    @strawberry.field
    def run_status_trial(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        sample: JSON,
        connection_id: str | None = None,
    ) -> StatusTrialType:
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        trial = ctx.container.type_document_service.run_status_trial(
            erp_type, connection_id, dict(sample)
        )
        return StatusTrialType(
            outcome=trial.outcome,
            matched_rule_id=trial.matched_rule_id,
            trace=[
                StatusTrialTraceType(rule_id=rid, outcome=outcome) for rid, outcome in trial.trace
            ],
        )

    @strawberry.field
    def users(self, info: Info[GraphQLContext, None]) -> list[UserType]:
        """The back-office accounts (User Settings page). ADMIN only."""
        ctx = info.context
        ctx.require_role("ADMIN")
        admin = _require_user_admin(ctx)
        try:
            return [_user_to_gql(u) for u in admin.list_users()]
        except httpx.HTTPStatusError as e:
            logger.exception("Keycloak admin error listing users")
            raise Exception("Could not load accounts right now. Please try again.") from e

    # --- BE-01: approvals ---
    @strawberry.field
    def pending_approvals(
        self, info: Info[GraphQLContext, None], kind: str | None = None
    ) -> list[ApprovalRequestType]:
        """Every PENDING request, optionally scoped to one `kind` ("erp_type_draft" /
        "subsidiary_move" / "conflict_resolution" / "connection_override") — lets a
        requester see their own request is still waiting, and an approver see everything
        open, not just a count."""
        ctx = info.context
        ctx.require_role(*BACK_OFFICE_ROLES)
        return [
            _approval_to_gql(r)
            for r in ctx.container.approvals.list(kind=kind, status=ApprovalStatus.PENDING)
        ]

    @strawberry.field
    def pending_approval_count(self, info: Info[GraphQLContext, None]) -> int:
        """ "Pending my approval" (BE-01 decision: a queryable badge, no email) — 0 for a
        role that can never approve anything, so a polled nav badge never has to branch on
        role itself."""
        ctx = info.context
        if ADMIN not in ctx.roles:
            return 0
        return ctx.container.approvals.pending_count(exclude_requested_by=ctx.username)

    # --- BE-18: Request Tester ---
    @strawberry.field
    def tester_setup(self, info: Info[GraphQLContext, None], erp_type: str) -> TesterSetupType:
        """Every real connection + sample order + operation for this erp_type (BE-18 AC2)
        — empty lists, not an error, for a type with no adapter yet (e.g. SAP) or no
        connections/orders yet, so the UI can show "nothing to test" rather than crash."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        normalized = normalize_erp_type(erp_type)
        connections = [
            c for c in ctx.container.erp_instances.list_active() if c.erp_type == normalized
        ]
        connection_ids = {str(c.erp_instance_id) for c in connections}
        orders = [
            v
            for v in ctx.container.projections.list_operator_views()
            if v.owning_erp_instance_id in connection_ids
        ]
        try:
            operations = ctx.container.adapter_for(normalized).list_operations()
        except UnknownErpType:
            operations = []
        return TesterSetupType(
            type_id=erp_type,
            connections=[
                TesterConnectionType(
                    id=str(c.erp_instance_id),
                    label=c.label,
                    environment="test" if c.environment == "sandbox" else "production",
                )
                for c in connections
            ],
            orders=[SampleOrderType(id=v.order_id, label=v.client_reference) for v in orders]
            or [SampleOrderType(id=SAMPLE_ORDER_ID, label="Sample order (no real orders yet)")],
            operations=[
                _operation_to_gql(name, method, writes) for name, method, writes in operations
            ],
        )

    @strawberry.field
    def prepare_tester_request(
        self,
        info: Info[GraphQLContext, None],
        connection_id: str,
        order_id: str,
        operation_id: str,
    ) -> PreparedRequestType | None:
        """The exact request `operation_id` would send against this real connection and
        order, without secrets, never sent (BE-18 AC2) — `None` when the connection/order
        doesn't exist or this erp_type's profile doesn't implement `operation_id`."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        target = ErpInstancesResolver(ctx.container.erp_instances, ctx.container.secrets).resolve(
            ErpInstanceId(connection_id)
        )
        if target is None:
            return None
        order_payload = _order_payload_for(ctx, order_id)
        if order_payload is None:
            return None
        try:
            adapter = ctx.container.adapter_for(target.erp_type)
            operations = {
                name: (method, writes) for name, method, writes in adapter.list_operations()
            }
        except UnknownErpType:
            return None
        if operation_id not in operations:
            return None
        step_preview = adapter.preview_request(target, operation_id, order_payload)
        if step_preview is None:
            return None
        method, writes = operations[operation_id]
        operation = _operation_to_gql(operation_id, method, writes)
        # From the catalog's `needs_secret`, not `profile.auth.default` — NetSuite and
        # Odoo both declare "NONE" there (each signs itself, bypassing the generic
        # `AuthConfig` probe) while still genuinely requiring a secret for every call.
        erp_instance = ctx.container.erp_instances.get(ErpInstanceId(connection_id))
        needs_auth = erp_instance.needs_secret if erp_instance else False
        return _prepared_request_to_gql(operation, step_preview, needs_auth=needs_auth)


@strawberry.type
class Mutation:
    @strawberry.mutation
    def register_erp_instance(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        label: str,
        base_url: str,
        credentials: JSON,
        auth: AuthConfigInput,
        webhook_secret_ref: str | None = None,
        environment: str = "production",
        timeout_seconds: float | None = None,
    ) -> ErpInstanceType:
        """`credentials` is the generic, adapter-interpreted bag (ADR-0012) — e.g. Odoo's
        `database`/`username`. `auth` is read only by the onboarding probe for a
        erp_instance with no adapter yet (ADR-0021): `auth.params` merge into the same
        `credentials` bag, `auth.authType` is stored alongside it, and `auth.secret` is
        the raw credential (password/API key/token) — generated into Key Vault
        here, never hand-pasted as a `secretRef`."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        merged_credentials = {str(k): str(v) for k, v in dict(credentials).items()}
        merged_credentials.update({str(k): str(v) for k, v in dict(auth.params).items()})
        try:
            erp_instance = service.register(
                erp_type=erp_type,
                label=label,
                base_url=base_url,
                credentials=merged_credentials,
                secret=auth.secret,
                auth_type=auth.auth_type,
                webhook_secret_ref=webhook_secret_ref,
                environment="sandbox" if environment == "sandbox" else "production",
                timeout_seconds=timeout_seconds,
                saved_by=ctx.username,
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        return _erp_instance_to_gql(ctx, erp_instance)

    # --- BE-05: Connect wizard draft persistence ---
    @strawberry.mutation
    def create_connection_draft(
        self, info: Info[GraphQLContext, None], type_id: str
    ) -> ConnectionDraftType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ConnectionDraftService(
            ctx.container.connection_drafts, ctx.container.secrets, ctx.container.erp_probe
        )
        try:
            draft = service.create(type_id)
        except ValueError as e:
            raise Exception(str(e)) from e
        return _connection_draft_to_gql(draft)

    @strawberry.mutation
    def save_connection_draft(
        self,
        info: Info[GraphQLContext, None],
        draft_id: str,
        patch: ConnectionDraftPatchInput,
        reached_step: int,
    ) -> ConnectionDraftType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ConnectionDraftService(
            ctx.container.connection_drafts, ctx.container.secrets, ctx.container.erp_probe
        )
        sign_in = (
            {
                "method": patch.sign_in.method,
                "loginUrl": patch.sign_in.login_url,
                "appId": patch.sign_in.app_id,
                "database": patch.sign_in.database,
                "secretExpiresOn": patch.sign_in.secret_expires_on,
            }
            if patch.sign_in is not None
            else None
        )
        try:
            draft = service.save(
                draft_id,
                reached_step=reached_step,
                type_id=patch.type_id,
                name=patch.name,
                address=patch.address,
                environment=patch.environment,
                sign_in=sign_in,
                subsidiaries=list(patch.subsidiaries) if patch.subsidiaries is not None else None,
                mapping=patch.mapping,
            )
        except ConnectionDraftNotFound as e:
            raise Exception("This setup was not found.") from e
        except ValueError as e:
            raise Exception(str(e)) from e
        return _connection_draft_to_gql(draft)

    @strawberry.mutation
    def delete_connection_draft(self, info: Info[GraphQLContext, None], draft_id: str) -> bool:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        ctx.container.connection_drafts.remove(draft_id)
        return True

    @strawberry.mutation
    def test_connection_draft_sign_in(
        self,
        info: Info[GraphQLContext, None],
        draft_id: str,
        method: str,
        login_url: str,
        app_id: str,
        secret: str,
        secret_expires_on: str | None = None,
        database: str | None = None,
    ) -> ConnectionDraftType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ConnectionDraftService(
            ctx.container.connection_drafts,
            ctx.container.secrets,
            ctx.container.erp_probe,
            ctx.container.native_erp_probe,
        )
        try:
            draft = service.test_sign_in(
                draft_id,
                method=method,
                login_url=login_url,
                app_id=app_id,
                secret=secret,
                secret_expires_on=secret_expires_on,
                saved_by=ctx.username,
                database=database,
            )
        except ConnectionDraftNotFound as e:
            raise Exception("This setup was not found.") from e
        except ValueError as e:
            raise Exception(str(e)) from e
        return _connection_draft_to_gql(draft)

    # --- BE-25: the wizard's "Go live" ---
    @strawberry.mutation
    def create_connection_from_draft(
        self, info: Info[GraphQLContext, None], draft_id: str
    ) -> ErpInstanceType:
        """Persists a real `ErpInstance` from a saved draft (BE-05) — the terminal step of
        the Connect wizard, replacing what used to only push into the frontend's in-memory
        fixture array. Reuses the same adapter-availability check `dryRunConnectionDraft`
        (BE-18) already runs, and the exact same register/secret-store path every other
        connection goes through (`ErpInstanceService.register`), not a second one invented
        for the wizard. The draft is deleted once the connection exists."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        draft_service = ConnectionDraftService(
            ctx.container.connection_drafts, ctx.container.secrets, ctx.container.erp_probe
        )
        try:
            draft = draft_service.get(draft_id)
        except ConnectionDraftNotFound as e:
            raise Exception("This setup was not found.") from e
        if not draft.name or not draft.address or not draft.environment:
            raise Exception("Name and address are missing. Go back to step 2.")
        erp_type = normalize_erp_type(draft.type_id)
        try:
            ctx.container.adapter_for(erp_type)
        except UnknownErpType as e:
            raise Exception(f"'{draft.type_id}' isn't supported yet.") from e
        secret = draft_service.resolve_secret(draft_id)
        if not secret:
            raise Exception("Save and test sign-in before going live.")
        spec = find_erp(erp_type)
        auth_type = spec.auth_type if spec is not None else "BASIC"
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        try:
            erp_instance = service.register(
                erp_type=erp_type,
                label=draft.name,
                base_url=draft.address,
                # BE-33: "username", matching what `AuthType.BASIC`/`OdooJsonRpcSender`
                # actually read from `credentials` — "appId" here was never read by either,
                # so Basic auth silently sent an empty username for every wizard-created
                # connection until this fix.
                credentials={
                    "username": draft.sign_in.get("appId", ""),
                    **(
                        {"database": draft.sign_in["database"]}
                        if draft.sign_in.get("database")
                        else {}
                    ),
                },
                secret=secret,
                auth_type=auth_type,
                environment="sandbox" if draft.environment == "sandbox" else "production",
                saved_by=ctx.username,
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        draft_service.delete(draft_id)
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def discover_orders(self, info: Info[GraphQLContext, None], erp_instance_id: str) -> int:
        """Pulls sales orders that already exist in this erp_instance's ERP but that the
        platform hasn't seen yet — e.g. one entered directly in NetSuite/Odoo rather than
        pushed out from here — and applies their current status. In production this also
        runs on a schedule (the worker's reconcile role); this profile has no such
        scheduler, so it's triggered on demand instead. Returns the number of status
        transitions applied, which can be 0 even when an order was newly adopted (its
        status just hadn't changed yet)."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        sweeper = ctx.container.reconcile_sweeper
        if sweeper is None:
            raise Exception("Order discovery isn't available for this erp_instance.")
        try:
            applied = sweeper.run(ErpInstanceId(erp_instance_id), [])
        except Exception as e:
            logger.exception("order discovery failed for erp_instance=%s", erp_instance_id)
            raise Exception("Could not check the ERP for new orders. Please try again.") from e
        # memory profile: a newly-adopted order's projection/locator update is queued on the
        # in-process bus, not applied inline — drain so it's visible to this same request's
        # caller immediately, not just on the next event the bus happens to process.
        ctx.container.drain()
        return applied

    @strawberry.mutation
    def create_binding(
        self,
        info: Info[GraphQLContext, None],
        tenant_id: str,
        erp_instance_id: str,
        erp_customer_id: str,
        name: str,
    ) -> BindingType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = BindingService(ctx.container.bindings, ctx.container.facts)
        binding = service.create_binding(
            tenant_id=TenantId(tenant_id),
            erp_instance_id=ErpInstanceId(erp_instance_id),
            erp_customer_id=erp_customer_id,
        )
        ctx.container.resellers.upsert(TenantId(tenant_id), name)
        return _binding_to_gql(binding)

    @strawberry.mutation
    def rename_reseller(
        self, info: Info[GraphQLContext, None], tenant_id: str, name: str
    ) -> ResellerType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        ctx.container.resellers.upsert(TenantId(tenant_id), name)
        reseller = ctx.container.resellers.get(TenantId(tenant_id))
        assert reseller is not None
        return _reseller_to_gql(reseller, ctx.container.webhook_endpoints)

    @strawberry.mutation
    def set_reseller_contact_email(
        self, info: Info[GraphQLContext, None], tenant_id: str, contact_email: str
    ) -> ResellerType:
        """BE-14 dependency: where its quote-out/PO-in/status-out email loop sends to."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        reseller = ctx.container.resellers.get(TenantId(tenant_id))
        if reseller is None:
            raise Exception(f"reseller not found: {tenant_id}")
        reseller.contact_email = contact_email.strip() or None
        ctx.container.resellers.update(reseller)
        return _reseller_to_gql(reseller, ctx.container.webhook_endpoints)

    @strawberry.mutation
    def pause_reseller(self, info: Info[GraphQLContext, None], tenant_id: str) -> ResellerType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        reseller = ctx.container.resellers.get(TenantId(tenant_id))
        if reseller is None:
            raise Exception(f"reseller not found: {tenant_id}")
        reseller.status = "paused"
        ctx.container.resellers.update(reseller)
        return _reseller_to_gql(reseller, ctx.container.webhook_endpoints)

    @strawberry.mutation
    def resume_reseller(self, info: Info[GraphQLContext, None], tenant_id: str) -> ResellerType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        reseller = ctx.container.resellers.get(TenantId(tenant_id))
        if reseller is None:
            raise Exception(f"reseller not found: {tenant_id}")
        reseller.status = "active"
        ctx.container.resellers.update(reseller)
        return _reseller_to_gql(reseller, ctx.container.webhook_endpoints)

    @strawberry.mutation
    def register_reseller_webhook(
        self,
        info: Info[GraphQLContext, None],
        tenant_id: str,
        name: str,
        url: str,
        event_types: list[str] | None = None,
        auth_type: str = "NONE",
        auth_params: JSON | None = None,
        auth_secret: str | None = None,
    ) -> WebhookEndpointCreatedType:
        """Adds a webhook URL for a reseller, on the reseller's behalf. The signing secret
        is returned once, here, so the operator can hand it to the reseller. `event_types`
        is the reseller's chosen subset of DISPATCHABLE_EVENT_TYPES to send; omitted or
        null subscribes to every one. `auth_type`, `auth_params` and `auth_secret` describe
        the credential we send to the URL."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = WebhookEndpointService(ctx.container.webhook_endpoints, ctx.container.secrets)
        try:
            endpoint, raw_secret = service.register(
                tenant_id=TenantId(tenant_id),
                name=name,
                url=url,
                event_types=frozenset(event_types) if event_types is not None else None,
                auth_type=AuthType(auth_type),
                auth_params={str(k): str(v) for k, v in dict(auth_params or {}).items()},
                auth_secret=auth_secret or None,
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        deliveries = ctx.container.webhook_deliveries.list_by_tenant(TenantId(tenant_id))
        return WebhookEndpointCreatedType(
            endpoint=endpoint_to_gql(endpoint, deliveries), signing_secret=raw_secret
        )

    @strawberry.mutation
    def set_conflict_severity_rule(
        self,
        info: Info[GraphQLContext, None],
        category: str,
        when_rejected: str,
        when_retrying: str,
    ) -> SeverityRuleType:
        """Changes how urgent one cause is. Applies to conflicts opened from now on."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            rule = ctx.container.conflicts.set_severity_rule(
                category, when_rejected=when_rejected, when_retrying=when_retrying
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        return _rule_to_gql(rule)

    @strawberry.mutation
    def resolve_conflict(
        self,
        info: Info[GraphQLContext, None],
        conflict_id: str,
        resolution: str,
        note: str,
    ) -> OrderConflictType:
        """An operator's manual decision - accept the ERP's rejection (ACCEPT_ERP), accept
        the reseller's order was right (ACCEPT_RESELLER), or dismiss it outright (DISMISS).
        Distinct from the automatic path (a later delivery succeeding), which this never
        touches. A resolution BE-06's `resolutionNeedsApproval` rule flags is opened as a
        pending `conflict_resolution` approval instead of applying immediately - the same
        rule for every caller (this mutation and `bulkResolveConflicts`), never a
        client-supplied flag."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            resolution_enum = Resolution(resolution)
        except ValueError as e:
            raise Exception(str(e)) from e
        try:
            conflict = ctx.container.conflicts.get(conflict_id)
        except ConflictNotFound as e:
            raise Exception(f"conflict not found: {e}") from e
        if not ctx.container.conflicts.is_open(conflict):
            raise Exception(f"conflict already resolved or dismissed: {conflict_id}")
        if conflict_id in _conflicts_pending_approval(ctx):
            raise Exception(f"conflict {conflict_id} is already waiting for an Admin's decision")
        if ctx.container.conflicts.resolution_needs_approval(conflict, resolution_enum):
            _open_conflict_resolution_approval(ctx, [conflict_id], resolution_enum, note)
            return _conflict_to_gql(conflict)
        conflict = ctx.container.conflicts.resolve(
            conflict_id, resolution=resolution_enum, note=note, performed_by=ctx.username
        )
        return _conflict_to_gql(conflict)

    @strawberry.mutation
    def bulk_resolve_conflicts(
        self,
        info: Info[GraphQLContext, None],
        conflict_ids: list[str],
        resolution: str,
        note: str = "",
    ) -> list[ConflictActionOutcomeType]:
        """`resolveConflict`, for the explicit list of conflict ids the operator is
        looking at - never a group id computed from a point-in-time `conflictGroups`
        read, which could be stale by the time of the click (same reasoning as
        `resendDeadLetters`/`purgeDeadLetters`). One outcome per id. Every id this
        action's resolution needs approval for shares one approval request, not one each
        - see `resolveConflict`."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            resolution_enum = Resolution(resolution)
        except ValueError as e:
            raise Exception(str(e)) from e
        pending = _conflicts_pending_approval(ctx)
        needs_approval: list[str] = []
        outcomes: list[ConflictActionOutcome] = []
        for conflict_id in conflict_ids:
            try:
                conflict = ctx.container.conflicts.get(conflict_id)
            except ConflictNotFound:
                outcomes.append(ConflictActionOutcome(conflict_id, ConflictActionStatus.NOT_FOUND))
                continue
            if not ctx.container.conflicts.is_open(conflict):
                outcomes.append(
                    ConflictActionOutcome(conflict_id, ConflictActionStatus.ALREADY_CLOSED)
                )
                continue
            if conflict_id in pending:
                outcomes.append(
                    ConflictActionOutcome(conflict_id, ConflictActionStatus.WAITING_FOR_APPROVAL)
                )
                continue
            if ctx.container.conflicts.resolution_needs_approval(conflict, resolution_enum):
                needs_approval.append(conflict_id)
                continue
            resolved = ctx.container.conflicts.resolve(
                conflict_id, resolution=resolution_enum, note=note, performed_by=ctx.username
            )
            status = (
                ConflictActionStatus.DISMISSED
                if resolved.status is ConflictStatus.DISMISSED
                else ConflictActionStatus.RESOLVED
            )
            outcomes.append(ConflictActionOutcome(conflict_id, status))
        if needs_approval:
            _open_conflict_resolution_approval(ctx, needs_approval, resolution_enum, note)
            outcomes.extend(
                ConflictActionOutcome(conflict_id, ConflictActionStatus.WAITING_FOR_APPROVAL)
                for conflict_id in needs_approval
            )
        return [_conflict_outcome_to_gql(o) for o in outcomes]

    @strawberry.mutation
    def request_conflict_resolution_approval(
        self,
        info: Info[GraphQLContext, None],
        conflict_ids: list[str],
        resolution: str,
        note: str = "",
    ) -> ApprovalRequestType:
        """Explicitly asks for an Admin's sign-off on a resolution, for a choice the UI
        itself marks `kind: "approval"` (e.g. honouring the reseller's quote over the
        ERP's price) - the same `conflict_resolution` request `resolveConflict`/
        `bulkResolveConflicts` open on their own when `resolutionNeedsApproval` says so,
        exposed directly for a choice that always wants it regardless of that rule."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            resolution_enum = Resolution(resolution)
        except ValueError as e:
            raise Exception(str(e)) from e
        pending = _conflicts_pending_approval(ctx)
        for conflict_id in conflict_ids:
            try:
                conflict = ctx.container.conflicts.get(conflict_id)
            except ConflictNotFound as e:
                raise Exception(f"conflict not found: {e}") from e
            if not ctx.container.conflicts.is_open(conflict):
                raise Exception(f"conflict already resolved or dismissed: {conflict_id}")
            if conflict_id in pending:
                raise Exception(
                    f"conflict {conflict_id} is already waiting for an Admin's decision"
                )
        return _approval_to_gql(
            _open_conflict_resolution_approval(ctx, conflict_ids, resolution_enum, note)
        )

    @strawberry.mutation
    def assign_conflict(
        self, info: Info[GraphQLContext, None], conflict_id: str
    ) -> OrderConflictType:
        """The signed-in operator claims a conflict — records them as the owner and moves it to
        IN_REVIEW (ADR-0027). Claiming one already in review just changes the owner."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            conflict = ctx.container.conflicts.assign(conflict_id, assignee=ctx.username)
        except ConflictNotFound as e:
            raise Exception(f"conflict not found: {e}") from e
        except ConflictClosed as e:
            raise Exception(f"conflict already resolved or dismissed: {e}") from e
        return _conflict_to_gql(conflict)

    @strawberry.mutation
    def retry_delivery(self, info: Info[GraphQLContext, None], order_id: str) -> bool:
        """Re-drive a failed delivery to the ERP after its cause was fixed (ADR-0027 step 4) —
        the "Retry" / "keep the reseller's order" action. Re-queues the order; its delivery
        conflict closes on its own when the retry succeeds."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        order = ctx.container.orders.get(order_id)
        try:
            order.retry_delivery()
        except OrderInvalidTransition as e:
            raise Exception(f"cannot retry delivery: {e}") from e
        ctx.container.orders.save(order)
        ctx.container.drain()
        return True

    @strawberry.mutation
    def resend_order_update(
        self, info: Info[GraphQLContext, None], order_id: str
    ) -> ResendOrderUpdateResultType:
        """BE-07: "resend this order's update to the reseller" — re-sends every delivery
        of this order that isn't already DELIVERED (same signed body, same eventId, so a
        reseller that dedupes on it sees nothing new), for every endpoint still active.
        Distinct from `retryDelivery`, which re-drives the ERP push itself; this only
        re-drives the reseller-facing webhook."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        delivered = ctx.container.webhook_dispatcher.resend_order(order_id)
        view = ctx.container.projections.get_operator_view(order_id)
        if view is None:
            raise Exception(f"order not found: {order_id}")
        order = _order_to_gql(
            ctx,
            view,
            open_conflict_order_ids=_open_conflict_order_ids(ctx),
            failed_delivery_order_ids=_failed_delivery_order_ids(ctx),
        )
        return ResendOrderUpdateResultType(order=order, delivered=delivered)

    @strawberry.mutation
    def bulk_retry_conflicts(
        self, info: Info[GraphQLContext, None], conflict_ids: list[str]
    ) -> list[ConflictActionOutcomeType]:
        """`retryDelivery`, for the explicit list of conflict ids the operator is
        looking at rather than their order ids - never a group id (same reasoning as
        `bulkResolveConflicts`). Retrying only re-queues delivery; the conflict closes on
        its own, later, when that delivery succeeds - so a success here is QUEUED, never
        RESOLVED. Two open conflicts on the same order (a DELIVERY and a RECONCILE one)
        share one retry rather than redriving the order twice."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        pending = _conflicts_pending_approval(ctx)
        outcomes: list[ConflictActionOutcome] = []
        retried_orders: dict[str, ConflictActionOutcome] = {}
        for conflict_id in conflict_ids:
            try:
                conflict = ctx.container.conflicts.get(conflict_id)
            except ConflictNotFound:
                outcomes.append(ConflictActionOutcome(conflict_id, ConflictActionStatus.NOT_FOUND))
                continue
            if not ctx.container.conflicts.is_open(conflict):
                outcomes.append(
                    ConflictActionOutcome(conflict_id, ConflictActionStatus.ALREADY_CLOSED)
                )
                continue
            if conflict_id in pending:
                outcomes.append(
                    ConflictActionOutcome(conflict_id, ConflictActionStatus.WAITING_FOR_APPROVAL)
                )
                continue
            already = retried_orders.get(conflict.order_id)
            if already is not None:
                outcomes.append(ConflictActionOutcome(conflict_id, already.status, already.error))
                continue
            order = ctx.container.orders.get(conflict.order_id)
            try:
                order.retry_delivery()
            except OrderInvalidTransition as e:
                outcome = ConflictActionOutcome(conflict_id, ConflictActionStatus.FAILED, str(e))
                retried_orders[conflict.order_id] = outcome
                outcomes.append(outcome)
                continue
            ctx.container.orders.save(order)
            outcome = ConflictActionOutcome(conflict_id, ConflictActionStatus.QUEUED)
            retried_orders[conflict.order_id] = outcome
            outcomes.append(outcome)
        ctx.container.drain()
        return [_conflict_outcome_to_gql(o) for o in outcomes]

    @strawberry.mutation
    def resend_dead_letters(
        self,
        info: Info[GraphQLContext, None],
        ids: list[str],
        verdict_at_time: str | None = None,
        bulk: bool = False,
    ) -> list[DeadLetterActionOutcomeType]:
        """Takes the exact ids the operator saw on screen, never a cluster id — the
        dead-letter queue is live Service Bus state that can change between a page load
        and a click. One outcome per id; a missing or failed id is reported, not raised."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        outcomes = ctx.container.dead_letters.resend(
            ids,
            performed_by=ctx.username,
            bulk=bulk,
            verdict_at_time=ClusterVerdict(verdict_at_time) if verdict_at_time else None,
        )
        return [_outcome_to_gql(o) for o in outcomes]

    @strawberry.mutation
    def purge_dead_letters(
        self,
        info: Info[GraphQLContext, None],
        ids: list[str],
        verdict_at_time: str | None = None,
        bulk: bool = False,
    ) -> list[DeadLetterActionOutcomeType]:
        """Permanent — purging discards the message. The UI must confirm with the
        operator (stating the count) before ever calling this."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        outcomes = ctx.container.dead_letters.purge(
            ids,
            performed_by=ctx.username,
            bulk=bulk,
            verdict_at_time=ClusterVerdict(verdict_at_time) if verdict_at_time else None,
        )
        return [_outcome_to_gql(o) for o in outcomes]

    @strawberry.mutation
    def pause_webhook_endpoint(
        self, info: Info[GraphQLContext, None], tenant_id: str, endpoint_id: str
    ) -> WebhookEndpointType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = WebhookEndpointService(ctx.container.webhook_endpoints, ctx.container.secrets)
        endpoint = service.pause(WebhookEndpointId(endpoint_id), tenant_id=TenantId(tenant_id))
        deliveries = ctx.container.webhook_deliveries.list_by_tenant(TenantId(tenant_id))
        return endpoint_to_gql(endpoint, deliveries)

    @strawberry.mutation
    def resume_webhook_endpoint(
        self, info: Info[GraphQLContext, None], tenant_id: str, endpoint_id: str
    ) -> WebhookEndpointType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = WebhookEndpointService(ctx.container.webhook_endpoints, ctx.container.secrets)
        endpoint = service.resume(WebhookEndpointId(endpoint_id), tenant_id=TenantId(tenant_id))
        deliveries = ctx.container.webhook_deliveries.list_by_tenant(TenantId(tenant_id))
        return endpoint_to_gql(endpoint, deliveries)

    @strawberry.mutation
    def test_webhook_endpoint(
        self, info: Info[GraphQLContext, None], tenant_id: str, endpoint_id: str
    ) -> WebhookTestResultType:
        """BE-10's connection test: fires one signed request at the endpoint right now,
        same signing/auth as a real delivery, without touching delivery history."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = WebhookEndpointService(ctx.container.webhook_endpoints, ctx.container.secrets)
        try:
            result, millis = service.test(
                WebhookEndpointId(endpoint_id),
                tenant_id=TenantId(tenant_id),
                sender=HttpWebhookSender(),
            )
        except WebhookEndpointNotFound as e:
            raise Exception(str(e)) from e
        return WebhookTestResultType(
            ok=result.success, status_code=result.status_code, error=result.error, millis=millis
        )

    @strawberry.mutation
    def cancel_order(self, info: Info[GraphQLContext, None], order_id: str, reason: str) -> bool:
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        ctx.container.order_service.cancel_order(OrderId(order_id), reason)
        ctx.container.drain()
        return True

    @strawberry.mutation
    def verify_binding(self, info: Info[GraphQLContext, None], binding_id: str) -> BindingType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = BindingService(ctx.container.bindings, ctx.container.facts)
        binding = service.verify_binding(BindingId(binding_id))
        return _binding_to_gql(binding)

    @strawberry.mutation
    def update_erp_instance(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        label: str,
        base_url: str,
        credentials: JSON,
        secret: str | None = None,
        environment: str | None = None,
        timeout_seconds: float | None = None,
    ) -> ErpInstanceType:
        """Edits a saved erp_instance. A blank or missing `secret` keeps the stored one;
        a missing `environment`/`timeoutSeconds` leaves either unchanged."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        try:
            erp_instance = service.update(
                ErpInstanceId(erp_instance_id),
                label=label,
                base_url=base_url,
                credentials={str(k): str(v) for k, v in dict(credentials).items()},
                secret=secret or None,
                environment="sandbox"
                if environment == "sandbox"
                else ("production" if environment == "production" else None),
                timeout_seconds=timeout_seconds,
                saved_by=ctx.username,
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def pause_erp_instance(
        self, info: Info[GraphQLContext, None], erp_instance_id: str
    ) -> ErpInstanceType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        erp_instance = service.pause(ErpInstanceId(erp_instance_id))
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def resume_erp_instance(
        self, info: Info[GraphQLContext, None], erp_instance_id: str
    ) -> ErpInstanceType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        erp_instance = service.resume(ErpInstanceId(erp_instance_id))
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def rename_erp_instance(
        self, info: Info[GraphQLContext, None], erp_instance_id: str, label: str
    ) -> ErpInstanceType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        try:
            erp_instance = service.rename(ErpInstanceId(erp_instance_id), label)
        except ValueError as e:
            raise Exception(str(e)) from e
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def set_request_limit(
        self, info: Info[GraphQLContext, None], erp_instance_id: str, max_concurrent: int
    ) -> ErpInstanceType:
        """BE-20: the max concurrent requests this connection allows (1-20, same range the
        UI's own form validates)."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        try:
            erp_instance = service.set_request_limit(ErpInstanceId(erp_instance_id), max_concurrent)
        except ValueError as e:
            raise Exception(str(e)) from e
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def send_sign_in_invite(
        self, info: Info[GraphQLContext, None], erp_instance_id: str, email: str
    ) -> SignInInviteType:
        """BE-19: emails `email` a time-limited, single-use link to finish signing in to
        an in-progress connection (`is_live` still false) — no operator account needed on
        their end."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = SignInInviteService(
            ctx.container.signin_invites,
            ErpInstanceService(
                ctx.container.erp_instances,
                ctx.container.facts,
                ctx.container.secrets,
                ctx.container.erp_probe,
            ),
            ctx.container.email_sender,
            ctx.container.settings.public_base_url,
        )
        try:
            invite = service.invite(ErpInstanceId(erp_instance_id), email, invited_by=ctx.username)
        except ValueError as e:
            raise Exception(str(e)) from e
        return SignInInviteType(email=invite.email, expires_at=invite.expires_at)

    @strawberry.mutation
    def test_erp_endpoint(
        self, info: Info[GraphQLContext, None], erp_instance_id: str, path: str = ""
    ) -> ProbeSampleType:
        """Reachability + auth check for an existing erp_instance (ADR-0021): fires one
        request at `path` against its stored base URL and credentials, returning what came
        back (or the ERP's error). Works for any erp_instance, adapter or not — distinct from
        `probeErpSamples`, which gates on mapping eligibility and serves onboarding only.

        When the erp_type's real adapter has its own `test_connection` (NetSuite's OAuth1
        signing, Odoo's JSON-RPC auth — see `NativeConnectionProbe`), that's used instead
        of the generic static-auth probe, which can't produce either; `path` is unused in
        that case, since the native check always does its own fixed, harmless request."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
            ctx.container.native_erp_probe,
        )
        try:
            sample = service.test_endpoint(ErpInstanceId(erp_instance_id), path=path)
        except ErpInstanceNotFoundRef as e:
            raise Exception(str(e)) from e
        return _probe_sample_to_gql(sample)

    @strawberry.mutation
    def run_connection_checks(
        self, info: Info[GraphQLContext, None], erp_instance_id: str
    ) -> ErpInstanceType:
        """BE-12: runs `sign_in`/`reachable` now (a live probe, same mechanism as
        `testErpEndpoint`) and returns the erp_instance with all four named checks and the
        health value they drive — `sending`/`reading` are never fired here, only read back
        from whatever a real delivery/reconcile last reported (see `ErpInstanceService
        .run_checks`)."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
            ctx.container.native_erp_probe,
        )
        try:
            service.run_checks(ErpInstanceId(erp_instance_id))
        except ErpInstanceNotFoundRef as e:
            raise Exception(str(e)) from e
        erp_instance = ctx.container.erp_instances.get(ErpInstanceId(erp_instance_id))
        assert erp_instance is not None
        return _erp_instance_to_gql(ctx, erp_instance)

    @strawberry.mutation
    def remove_binding(self, info: Info[GraphQLContext, None], binding_id: str) -> BindingType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        service = BindingService(ctx.container.bindings, ctx.container.facts)
        return _binding_to_gql(service.remove_binding(BindingId(binding_id)))

    # --- subsidiary + quotes (FR-B / FR-C) ---
    @strawberry.mutation
    def create_subsidiary(
        self,
        info: Info[GraphQLContext, None],
        name: str,
        country: str,
        language: str,
        time_zone: str = "",
        currency: str = "",
    ) -> SubsidiaryType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        company = ctx.container.quote_service.create_subsidiary(
            name=name, country=country, language=language, time_zone=time_zone, currency=currency
        )
        return _company_to_gql(ctx, company)

    @strawberry.mutation
    def rename_subsidiary(
        self, info: Info[GraphQLContext, None], subsidiary_id: str, name: str
    ) -> SubsidiaryType:
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            company = ctx.container.quote_service.rename_subsidiary(subsidiary_id, name)
        except ValueError as e:
            raise Exception(str(e)) from e
        return _company_to_gql(ctx, company)

    @strawberry.mutation
    def delete_subsidiary(self, info: Info[GraphQLContext, None], subsidiary_id: str) -> bool:
        """Hard-removes a subsidiary with no active ERP route. Does NOT check whether any
        order was ever placed under it — only that nothing currently routes through it;
        removing one with real order history would orphan that history's subsidiary_id."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            ctx.container.quote_service.remove_subsidiary(subsidiary_id)
        except ValueError as e:
            raise Exception(str(e)) from e
        return True

    @strawberry.mutation
    def delete_erp_instance(self, info: Info[GraphQLContext, None], erp_instance_id: str) -> bool:
        """Hard-removes a erp_instance — unlike pause/resume, it's actually gone from the
        table. Refuses one still referenced by a binding or a subsidiary's ERP route, so
        routing/delivery can never be left pointing at a row that no longer exists."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        in_use_by_binding = any(
            b.erp_instance_id == erp_instance_id for b in ctx.container.bindings.list_all()
        )
        if in_use_by_binding:
            raise Exception(
                f"erp_instance '{erp_instance_id}' still has a binding to it — remove that first"
            )
        in_use_by_route = any(
            ctx.container.quote_service.get_erp_route(s.subsidiary_id) == erp_instance_id
            for s in ctx.container.quote_service.list_subsidiaries()
        )
        if in_use_by_route:
            raise Exception(
                f"erp_instance '{erp_instance_id}' is still a subsidiary's ERP route — "
                "repoint that subsidiary first"
            )
        service = ErpInstanceService(
            ctx.container.erp_instances,
            ctx.container.facts,
            ctx.container.secrets,
            ctx.container.erp_probe,
        )
        try:
            service.delete(ErpInstanceId(erp_instance_id))
        except ErpInstanceNotFoundRef as e:
            raise Exception(str(e)) from e
        return True

    @strawberry.mutation
    def set_erp_route(
        self,
        info: Info[GraphQLContext, None],
        subsidiary_id: str,
        erp_instance_id: str,
        erp_company_id: str,
    ) -> SubsidiaryType:
        """Which ERP erp_instance this subsidiary uses, and which company id on that
        erp_instance is this subsidiary. The company id is read off the quotation.

        First assignment (or re-asserting the same erp_instance) only — BE-01: once a
        subsidiary already has a different route, moving it needs `requestSubsidiaryMove`
        and an ADMIN's approval, not a direct call here."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        current = ctx.container.quote_service.get_erp_route(subsidiary_id)
        if current is not None and current != erp_instance_id:
            raise Exception(
                f"subsidiary '{subsidiary_id}' already routes to '{current}' — use "
                "requestSubsidiaryMove, which needs approval, to change it"
            )
        ctx.container.quote_service.set_erp_route(subsidiary_id, erp_instance_id, erp_company_id)
        company = ctx.container.quote_service.get_subsidiary(subsidiary_id)
        assert company is not None
        return _company_to_gql(ctx, company)

    @strawberry.mutation
    def issue_quote(
        self,
        info: Info[GraphQLContext, None],
        tenant_id: str,
        subsidiary_id: str,
        end_customer_name: str,
        ship_to: str,
        currency: str,
        valid_from: str,
        valid_until: str,
        lines: list[QuoteLineInput],
    ) -> QuoteType:
        """Operator issues a priced quote to a reseller (FR-B1). The reseller then places
        an order against it with `submitOrder` — each line priced from here, never from
        whatever the order itself claims."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        quote_lines = [
            QuoteLine(
                product_key=line.product_key,
                name=line.name,
                kind=line.kind,
                unit_price=Money(Decimal(str(line.unit_price)), currency),
                unit_of_measure=line.unit_of_measure,
                tax_rate=(
                    TaxRate(
                        code=line.tax_code,
                        rate=Decimal(str(line.tax_rate)),
                        inclusive=line.tax_inclusive,
                    )
                    if line.tax_code and line.tax_rate is not None
                    else None
                ),
                line_discount=(
                    Money(Decimal(str(line.line_discount)), currency)
                    if line.line_discount is not None
                    else None
                ),
            )
            for line in lines
        ]
        try:
            quote = ctx.container.quote_service.issue_quote(
                tenant_id=TenantId(tenant_id),
                subsidiary_id=subsidiary_id,
                end_customer=EndCustomer(name=end_customer_name, ship_to=ship_to),
                currency=currency,
                valid_from=date.fromisoformat(valid_from),
                valid_until=date.fromisoformat(valid_until),
                lines=quote_lines,
            )
        except (ValueError, NoErpRouteConfigured, ResellerPaused) as e:
            raise Exception(str(e)) from e
        return _quote_to_gql(quote)

    @strawberry.mutation
    def submit_order(
        self,
        info: Info[GraphQLContext, None],
        quote_id: str,
        client_reference: str,
        lines: list[OrderLineRequestInput],
    ) -> OperatorOrder:
        """Places a new order against an issued quote, on the reseller's behalf (FR-B2) —
        starts the real order lifecycle (OrderSubmitted -> ... -> SENT_TO_ERP/REJECTED).
        Unlike `observeErpOrder`, which only adopts an order that already exists in the
        ERP, this one creates it."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            order_id = ctx.container.quote_order_intake.submit(
                quote_id=quote_id,
                client_reference=client_reference,
                lines=[(line.product_key, Decimal(str(line.quantity))) for line in lines],
            )
        except (QuoteNotFound, QuoteNotValid, PriceNotQuoted, ResellerPaused) as e:
            raise Exception(str(e)) from e
        ctx.container.drain()
        # memory profile: drain() ran the projector inline, so the view is there already.
        # postgres profile: drain() is a no-op - a separate worker consumer projects this
        # order asynchronously, with no ordering guarantee relative to this request. Poll
        # briefly rather than assume either profile's timing.
        view = ctx.container.projections.get_operator_view(str(order_id))
        for _ in range(20):
            if view is not None:
                break
            time.sleep(0.25)
            view = ctx.container.projections.get_operator_view(str(order_id))
        if view is None:
            raise Exception(
                f"Order {order_id} was submitted but is not yet visible; check back shortly."
            )
        return _order_to_gql(
            ctx,
            view,
            open_conflict_order_ids=_open_conflict_order_ids(ctx),
            failed_delivery_order_ids=_failed_delivery_order_ids(ctx),
        )

    @strawberry.mutation
    def send_quote_email(self, info: Info[GraphQLContext, None], quote_id: str) -> bool:
        """BE-14's quote-out: emails an issued quote's summary to the reseller's contact
        address — the step that lets a reseller who only exchanges email learn a quote
        was issued at all, without an operator bridging it by hand outside the app."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        quote = ctx.container.quote_service.get_quote(quote_id)
        if quote is None:
            raise Exception(f"unknown quote '{quote_id}'")
        reseller = ctx.container.resellers.get(quote.tenant_id)
        if reseller is None or not reseller.contact_email:
            raise Exception(f"reseller '{quote.tenant_id}' has no contact email on file")
        subject, body = ctx.container.quote_service.render_quote_email(quote)
        ctx.container.email_sender.send(reseller.contact_email, subject, body)
        return True

    @strawberry.mutation
    def extract_purchase_order(
        self,
        info: Info[GraphQLContext, None],
        tenant_id: str,
        filename: str,
        pdf_base64: str,
    ) -> PurchaseOrderDraftType:
        """BE-14's PO-in: an operator uploads the PDF a reseller emailed back; this reads
        it (LLM extraction, OCR for scanned pages included — see `DocumentLlmClient`) and
        returns a draft — product/quantity per line, the reseller's own PO number, and
        which of their quotes it matches — for the operator to review. Never prices a
        line (`submitOrder`, called separately once the operator confirms, always prices
        from the quote on file) and never writes anything: nothing here is `submitOrder`
        itself, only the proposal in front of it."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        try:
            pdf_bytes = base64.b64decode(pdf_base64, validate=True)
        except Exception as e:
            raise Exception(f"'{filename}' is not valid base64: {e}") from e
        try:
            draft = ctx.container.po_extraction.extract(
                tenant_id=TenantId(tenant_id), pdf_bytes=pdf_bytes
            )
        except UnsupportedPdf as e:
            raise Exception(str(e)) from e
        return _po_draft_to_gql(draft)

    @strawberry.mutation
    def set_vendor_date(
        self, info: Info[GraphQLContext, None], order_id: str, line_id: str, vendor_date: str
    ) -> bool:
        """Purchasing bought the line from the maker on `vendor_date` — "scheduled" (FR-E1).
        No Vendor Order document yet (FR-E2)."""
        ctx = info.context
        ctx.require_role("ORDER_OPS")
        order = ctx.container.orders.get(order_id)
        order.set_vendor_date(line_id, vendor_date)
        ctx.container.orders.save(order)
        ctx.container.drain()
        return True

    # --- ERP field-mapping proposer ---
    @strawberry.mutation
    def register_canonical_schema(
        self, info: Info[GraphQLContext, None], name: str, csv_text: str
    ) -> CanonicalSchemaType:
        """Register (or replace) a canonical field list — a CSV of `field,description`
        rows — reusable by name across many proposal jobs."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            ctx.container.mapping_service.register_schema(name, csv_text)
        except EmptyCanonicalSchema as e:
            raise Exception(str(e)) from e
        return CanonicalSchemaType(
            name=name, field_count=ctx.container.mapping_service.field_count(name)
        )

    @strawberry.mutation
    def submit_mapping(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        sample_files: list[SampleFileInput],
        schema_name: str | None = None,
        canonical_fields_csv: str | None = None,
    ) -> MappingJobType:
        """Submit an ERP's sample export(s) for a draft mapping against a canonical field
        list (a registered `schemaName` OR an inline `canonicalFieldsCsv`). `erpInstanceId`
        must be one of `mappableErpInstances` (ADR-0021/0022) — the manual-upload fallback
        for whatever auth the live probe can't handle. Returns the enqueued job; poll
        `mappingJob(jobId)` for the result."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            job = ctx.container.mapping_service.submit_job(
                erp_instance_id=erp_instance_id,
                sample_files={f.filename: f.content for f in sample_files},
                schema_name=schema_name,
                canonical_fields_csv=canonical_fields_csv,
            )
        except (
            CanonicalSchemaNotFound,
            EmptyCanonicalSchema,
            NoCanonicalFields,
            ErpInstanceNotFound,
            ErpTypeNotEligible,
            ValueError,
        ) as e:
            raise Exception(str(e)) from e
        # Memory profile has no worker — process inline so the result is ready on the next
        # poll. In the postgres profile this is a no-op; the `mapping` worker role runs it.
        ctx.container.mapping_process_pending()
        refreshed = ctx.container.mapping_service.get_job(job.job_id)
        return _mapping_job_to_gql(refreshed if refreshed is not None else job)

    @strawberry.mutation
    def probe_erp_samples(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        requests: list[SampleRequestInput],
    ) -> list[ProbeSampleType]:
        """Test an already-registered erp_instance before committing to a mapping job
        (ADR-0021): fires each sample request using that erp_instance's stored auth, and
        returns what came back (or the error), with no job created yet."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            results = ctx.container.mapping_service.probe_samples(
                erp_instance_id=erp_instance_id,
                requests=_sample_requests_from_input(requests),
            )
        except (ErpInstanceNotFound, ErpTypeNotEligible, ValueError) as e:
            raise Exception(str(e)) from e
        return [_probe_sample_to_gql(s) for s in results]

    @strawberry.mutation
    def suggest_sample_requests(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        schema_name: str | None = None,
        canonical_fields_csv: str | None = None,
    ) -> list[SuggestedRequestType]:
        """An LLM's best guess at which record kinds (and REST paths) to pull live from
        this erp_instance's ERP, grounded in whichever canonical fields were picked above —
        a starting point for "Sample requests", never fired itself. Every suggestion is
        still just a label/method/path the operator sees and can edit before anything
        actually calls out (`probeErpSamples`/`submitMappingFromProbe`)."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            suggestions = ctx.container.sample_request_suggestion.suggest(
                erp_instance_id=erp_instance_id,
                schema_name=schema_name,
                canonical_fields_csv=canonical_fields_csv,
            )
        except (
            CanonicalSchemaNotFound,
            EmptyCanonicalSchema,
            NoCanonicalFields,
            ErpInstanceNotFound,
            ErpTypeNotEligible,
            ValueError,
        ) as e:
            raise Exception(str(e)) from e
        return [_suggested_request_to_gql(s) for s in suggestions]

    @strawberry.mutation
    def submit_mapping_from_probe(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        requests: list[SampleRequestInput],
        schema_name: str | None = None,
        canonical_fields_csv: str | None = None,
    ) -> MappingJobType:
        """Probes the erp_instance live, then submits the fetched samples as a mapping job —
        same downstream review/approve flow as `submitMapping`. Raises if any sample
        request failed, since a partial sample set would silently bias the proposal."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            job = ctx.container.mapping_service.submit_job_from_probe(
                erp_instance_id=erp_instance_id,
                requests=_sample_requests_from_input(requests),
                schema_name=schema_name,
                canonical_fields_csv=canonical_fields_csv,
            )
        except (
            CanonicalSchemaNotFound,
            EmptyCanonicalSchema,
            NoCanonicalFields,
            ErpInstanceNotFound,
            ErpTypeNotEligible,
            ProbeFailed,
            ValueError,
        ) as e:
            raise Exception(str(e)) from e
        ctx.container.mapping_process_pending()
        refreshed = ctx.container.mapping_service.get_job(job.job_id)
        return _mapping_job_to_gql(refreshed if refreshed is not None else job)

    @strawberry.mutation
    def approve_mapping(self, info: Info[GraphQLContext, None], job_id: str) -> MappingJobType:
        """Approve a reviewed mapping and hand it to the adapter-codegen service. Poll
        `adapterRun(jobId)` for the branch/PR. The mapping is treated as ground truth —
        review it first."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            job = ctx.container.mapping_service.approve(job_id)
        except MappingJobNotFound as e:
            raise Exception(f"mapping job not found: {e}") from e
        except MappingNotReady as e:
            raise Exception(str(e)) from e
        return _mapping_job_to_gql(job)

    # --- BE-08: ERP type document ---
    @strawberry.mutation
    def save_type_document_draft(
        self, info: Info[GraphQLContext, None], erp_type: str, base_version: int, content_text: str
    ) -> SaveDocumentResultType:
        """Saves a new draft version (`baseVersion` must be the current highest version —
        a stale value means someone else saved first; re-read and retry). Always returns
        the computed checks; `saved` is false (nothing persisted) when `syntax`/`schema`
        fails."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            result = ctx.container.type_document_service.save_draft(
                erp_type, content_text, base_version, ctx.username
            )
        except StaleVersion as e:
            raise Exception(str(e)) from e
        _open_draft_approval(ctx, erp_type, result, ctx.username)
        return SaveDocumentResultType(
            saved=result.saved,
            checks=[_check_to_gql(c) for c in result.checks],
            view=_document_view_to_gql(result.view),
        )

    @strawberry.mutation
    def save_connection_override_draft(
        self,
        info: Info[GraphQLContext, None],
        erp_instance_id: str,
        erp_type: str,
        content_text: str,
    ) -> bool:
        """`contentText` is an `InstanceOverrideContent` JSON blob — `fieldOverrides`/
        `statusRuleOverrides` keyed by the type-level id each replaces (see
        `InstanceOverrideContent`'s docstring); a fresh key with no matching type-level id
        is a connection-only addition. Always a new version (BE-26) — the connection's
        existing live override, if any, keeps applying to real orders until this draft
        goes through `approveRequest` (BE-21) like every other kind."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            override = ctx.container.type_document_service.save_instance_override_draft(
                erp_instance_id, erp_type, content_text, ctx.username
            )
        except InvalidDocument as e:
            raise Exception(str(e)) from e
        _open_override_draft_approval(ctx, erp_instance_id, override.version, ctx.username)
        return True

    # --- BE-01: generic pending/approve/reject (ERP type drafts + subsidiary moves) ---
    @strawberry.mutation
    def approve_request(
        self, info: Info[GraphQLContext, None], approval_id: str
    ) -> ApprovalRequestType:
        """ADMIN approves a pending request (BE-01 decision) — applies that kind's effect
        (promotes the draft to live, applies the subsidiary's new route, ...) first, and
        only then marks it APPROVED; a requester can never approve their own request,
        enforced here, not just hidden in the UI."""
        ctx = info.context
        ctx.require_role("ADMIN")
        try:
            decided = ctx.container.approvals.approve(approval_id, ctx.username)
        except (ApprovalNotFound, ApprovalNotPending, SelfApprovalNotAllowed) as e:
            raise Exception(str(e)) from e
        return _approval_to_gql(decided)

    @strawberry.mutation
    def reject_request(
        self, info: Info[GraphQLContext, None], approval_id: str, note: str = ""
    ) -> ApprovalRequestType:
        ctx = info.context
        ctx.require_role("ADMIN")
        try:
            decided = ctx.container.approvals.reject(approval_id, ctx.username, note)
        except (ApprovalNotFound, ApprovalNotPending, SelfApprovalNotAllowed) as e:
            raise Exception(str(e)) from e
        return _approval_to_gql(decided)

    @strawberry.mutation
    def request_subsidiary_move(
        self,
        info: Info[GraphQLContext, None],
        subsidiary_id: str,
        erp_instance_id: str,
        erp_company_id: str,
        switch_over_on: str,
        note: str = "",
    ) -> ApprovalRequestType:
        """Asks to move a subsidiary to another ERP connection (BE-09's minimal slice of
        BE-01's workflow). Changes nothing until an ADMIN approves it — approving runs the
        existing `setErpRoute` logic (BE-09: applying immediately on approval is an
        accepted first cut; a scheduled switch-over on `switchOverOn` is not built)."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        quotes = ctx.container.quote_service
        if quotes.get_subsidiary(subsidiary_id) is None:
            raise Exception(f"unknown subsidiary '{subsidiary_id}'")
        if not erp_company_id.strip():
            raise Exception("erpCompanyId is required to move a subsidiary")
        owner = quotes.erp_instance_owner(erp_instance_id)
        if owner is not None and owner != subsidiary_id:
            raise Exception(
                f"erp_instance '{erp_instance_id}' already belongs to subsidiary '{owner}'"
            )
        request = ctx.container.approvals.request(
            "subsidiary_move",
            subsidiary_id,
            {
                "erp_instance_id": erp_instance_id,
                "erp_company_id": erp_company_id,
                "switch_over_on": switch_over_on,
                "note": note,
            },
            ctx.username,
        )
        return _approval_to_gql(request)

    # --- BE-13: Field Mapping chat — real extraction, never auto-applied ---
    @strawberry.mutation
    def propose_field_mapping_change(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        message: str,
        connection_id: str | None = None,
        field_id: str | None = None,
        history: list[ChatHistoryEntryInput] | None = None,
    ) -> ChatProposalReplyType:
        """Resolves the message to a structured, reviewable change against the real,
        currently-effective Field Mapping fields (never a client-supplied snapshot) — or a
        clarifying question when it can't. Writes nothing; `applyFieldMappingChatChange`
        does that, and only once the operator explicitly accepts."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        rows = ctx.container.type_document_service.get_merged_fields(erp_type, connection_id)
        fields = [row.field for row in rows]
        try:
            reply = ctx.container.mapping_chat_proposer.propose(
                fields=fields,
                message=message,
                history=[(h.role, h.text) for h in (history or [])],
                open_field_id=field_id,
            )
        except ValueError as e:
            raise Exception(f"couldn't process that message: {e}") from e
        base_version = ctx.container.type_document_service.current_version(erp_type)
        return _chat_proposal_to_gql(reply, base_version=base_version)

    @strawberry.mutation
    def apply_field_mapping_chat_change(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        field_id: str,
        new_transform: str,
        new_rule: JSON,
        base_version: int,
    ) -> SaveDocumentResultType:
        """Accepts one chat-proposed change (BE-13): saves it as a new draft version
        through the same path `saveTypeDocumentDraft` uses. `baseVersion` must be the
        version the proposal was made against — a stale value means the document changed
        since, so this is rejected rather than silently overwriting it."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            result = ctx.container.type_document_service.apply_field_change(
                erp_type, field_id, new_transform, new_rule, base_version, ctx.username
            )
        except (StaleVersion, TypeDocumentNotFound) as e:
            raise Exception(str(e)) from e
        _open_draft_approval(ctx, erp_type, result, ctx.username)
        return SaveDocumentResultType(
            saved=result.saved,
            checks=[_check_to_gql(c) for c in result.checks],
            view=_document_view_to_gql(result.view),
        )

    # --- BE-02: Connection-level chat — real extraction, never auto-applied ---
    @strawberry.mutation
    def propose_connection_field_override(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        erp_instance_id: str,
        connection_name: str,
        message: str,
        field_key: str | None = None,
        history: list[ChatHistoryEntryInput] | None = None,
    ) -> ConnectionOverrideReplyType:
        """Resolves the message to a structured, reviewable override of one field already
        mapped for this connection (never a brand-new, invented field — see
        `connection_override_proposal.py`), or a clarifying question when it can't. Writes
        nothing; `applyConnectionFieldOverride` does that, and only once the operator
        explicitly accepts. The reply carries the override's current `baseToken` so the
        accept step can detect a change made in between."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        rows = ctx.container.type_document_service.get_merged_fields(erp_type, erp_instance_id)
        fields = _overridable_fields(rows)
        try:
            reply = ctx.container.connection_override_proposer.propose(
                fields=fields,
                connection_name=connection_name,
                message=message,
                history=[(h.role, h.text) for h in (history or [])],
                open_field_key=field_key,
            )
        except ValueError as e:
            raise Exception(f"couldn't process that message: {e}") from e
        current = ctx.container.type_document_service.get_instance_override(erp_instance_id)
        example_checks = (
            ctx.container.type_document_service.preview_override_examples(
                erp_type,
                erp_instance_id,
                reply.change.field_key,
                reply.change.new_transform,
                reply.change.new_rule,
            )
            if reply.change is not None
            else []
        )
        return _connection_override_reply_to_gql(
            reply,
            base_token=current.updated_at if current is not None else None,
            overrides_live_change=current.status == "live" if current is not None else False,
            example_checks=example_checks,
        )

    @strawberry.mutation
    def apply_connection_field_override(
        self,
        info: Info[GraphQLContext, None],
        erp_type: str,
        erp_instance_id: str,
        field_key: str,
        new_transform: str,
        new_rule: JSON,
        base_token: str | None = None,
    ) -> bool:
        """Accepts one chat-proposed connection override (BE-02): merges it into this
        connection's own draft, keeping every other override as it was (see
        `apply_instance_field_override`). `baseToken` must be the value
        `proposeConnectionFieldOverride` returned — a stale value means someone else saved
        for this connection since, so this is rejected rather than silently overwriting it.
        Always a new version (BE-26) that waits for `approveRequest` (BE-21) like
        `saveConnectionOverrideDraft` — the connection's existing live override, if any, is
        never touched by this."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            updated = ctx.container.type_document_service.apply_instance_field_override(
                erp_instance_id,
                erp_type,
                field_key,
                new_transform,
                new_rule,
                base_token,
                ctx.username,
            )
        except (StaleOverride, TypeDocumentNotFound) as e:
            raise Exception(str(e)) from e
        _open_override_draft_approval(ctx, erp_instance_id, updated.version, ctx.username)
        return True

    @strawberry.mutation
    def create_user(
        self,
        info: Info[GraphQLContext, None],
        username: str,
        email: str,
        first_name: str,
        last_name: str,
        password: str,
        role: str,
    ) -> UserType:
        """Add a back-office account and set its role. ADMIN only."""
        ctx = info.context
        ctx.require_role("ADMIN")
        admin = _require_user_admin(ctx)
        try:
            user = admin.create_user(
                username=username,
                email=email,
                first_name=first_name,
                last_name=last_name,
                password=password,
                role=role,
            )
        except ValueError as e:
            raise Exception(str(e)) from e
        except httpx.HTTPStatusError as e:
            logger.exception("Keycloak admin error creating user")
            raise Exception("Could not create the account right now. Please try again.") from e
        return _user_to_gql(user)

    @strawberry.mutation
    def remove_user(self, info: Info[GraphQLContext, None], user_id: str) -> bool:
        """Remove a back-office account. ADMIN only."""
        ctx = info.context
        ctx.require_role("ADMIN")
        admin = _require_user_admin(ctx)
        try:
            admin.remove_user(user_id)
        except httpx.HTTPStatusError as e:
            logger.exception("Keycloak admin error removing user %s", user_id)
            raise Exception("Could not remove the account right now. Please try again.") from e
        return True

    @strawberry.mutation
    def set_user_role(self, info: Info[GraphQLContext, None], user_id: str, role: str) -> bool:
        """Change which of the three back-office roles an account holds. ADMIN only."""
        ctx = info.context
        ctx.require_role("ADMIN")
        admin = _require_user_admin(ctx)
        try:
            admin.set_user_role(user_id, role)
        except ValueError as e:
            raise Exception(str(e)) from e
        except httpx.HTTPStatusError as e:
            logger.exception("Keycloak admin error setting role for user %s", user_id)
            raise Exception(
                "Could not update the account's role right now. Please try again."
            ) from e
        return True

    # --- BE-18: Connect wizard dry run + Request Tester ---
    @strawberry.mutation
    def dry_run_connection_draft(
        self, info: Info[GraphQLContext, None], erp_type: str, address: str
    ) -> DryRunResultType:
        """BE-18 AC1: the Connect wizard's dry run — never touches the network (no
        connection exists yet), checked against a fixed sample order so every erp_type
        shows the same shape of request before go-live. `address` is the draft's own base
        URL field."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        try:
            adapter = ctx.container.adapter_for(normalize_erp_type(erp_type))
        except UnknownErpType:
            return DryRunResultType(
                checks=[
                    DryRunCheckType(label=f"'{erp_type}' isn't supported yet.", outcome="failed")
                ],
                receives=[],
                request="",
            )
        result = adapter.dry_run_submit(_SAMPLE_DRY_RUN_ORDER, {}, base_url=address)
        return _dry_run_result_to_gql(result)

    @strawberry.mutation
    def run_tester_request(
        self,
        info: Info[GraphQLContext, None],
        connection_id: str,
        order_id: str,
        operation_id: str,
        mode: str,
    ) -> RunResultType:
        """BE-18 AC2: "preview" sends nothing — `prepareTesterRequest` already showed the
        built request, and this backend keeps no "last saved answer" to show instead, so
        it says so rather than faking one. "live" actually sends it, and refuses to send a
        write (`submit`/`cancel`) for real on anything but a sandbox connection — the UI's
        own guard isn't enough on its own."""
        ctx = info.context
        ctx.require_role("INTEGRATION")
        if mode not in ("preview", "live"):
            raise Exception(f"unknown run mode {mode!r}")
        erp_instance = ctx.container.erp_instances.get(ErpInstanceId(connection_id))
        if erp_instance is None:
            raise Exception("Connection not found.")
        if mode == "preview":
            return RunResultType(
                mode="preview",
                http_status=None,
                duration_ms=None,
                saved_at=None,
                values=[],
                understood=[],
                raw="Preview only \u2014 nothing was sent.",
            )
        target = ErpInstancesResolver(ctx.container.erp_instances, ctx.container.secrets).resolve(
            ErpInstanceId(connection_id)
        )
        if target is None:
            raise Exception("Connection not found.")
        order_payload = _order_payload_for(ctx, order_id)
        if order_payload is None:
            raise Exception("Order not found.")
        try:
            adapter = ctx.container.adapter_for(target.erp_type)
            operation_ids = {name for name, _method, _writes in adapter.list_operations()}
        except UnknownErpType as e:
            raise Exception(str(e)) from e
        if operation_id not in operation_ids:
            raise Exception(f"'{operation_id}' isn't available for this connection.")
        # Gated on `WRITE_OPERATIONS`, the same constant `list_operations()` uses for the
        # `writes` flag the UI's own guard reads — not a per-step "looks like a write HTTP
        # method" guess, which a read built as a POST (NetSuite's SuiteQL search, Odoo's
        # `search_read`) would trip too. The UI's own guard isn't enough on its own
        # (advisor review): this is the real refusal.
        if operation_id in WRITE_OPERATIONS and erp_instance.environment != "sandbox":
            raise Exception(
                "Sending orders for real only works on a sandbox connection, so no real "
                "order is ever created by accident."
            )
        sender = _RecordingHttpSender(RestHttpSender())
        jsonrpc = _RecordingJsonRpcSender(OdooJsonRpcSender())
        try:
            value = adapter.run_request_live(
                target, operation_id, order_payload, sender=sender, jsonrpc=jsonrpc
            )
        except (TransportError, ProfileHttpError, MappingError, HoldForReview) as e:
            return _run_result_to_gql("live", {"error": str(e)}, sender, jsonrpc, error=str(e))
        return _run_result_to_gql("live", value, sender, jsonrpc)


def build_operator_schema() -> strawberry.Schema:
    return strawberry.Schema(
        query=Query, mutation=Mutation, extensions=[QueryDepthLimiter(max_depth=10)]
    )
