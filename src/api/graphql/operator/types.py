"""Operator GraphQL types — may include ERP identity (operator screens only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import strawberry

from src.shared.types import ErpInstanceId, TenantId

from .order_timeline import TimelineEvent, build_order_timeline

if TYPE_CHECKING:
    # `strawberry.scalars.JSON` is a `NewType` instance, not a type form, so type
    # checkers reject it in annotation position ("expected a type form, got instance
    # of NewType"). Alias it to `Any` for the checker; at runtime it stays the real
    # Strawberry scalar below, so the generated schema keeps its `JSON` scalar.
    JSON = Any
    from strawberry.types import Info

    from ..context import GraphQLContext
else:
    JSON = strawberry.scalars.JSON


def _latest_line_item_codes(ctx: GraphQLContext, order_id: str) -> dict[str, str]:
    """BE-07: the ERP-native item code per platform line_id, from the most recent
    `OrderSentToErp` event — scans this one order's event stream (small), called once per
    line that asks for it. ponytail: re-scans per line; memoize per request if an order
    detail page ever has enough lines for that to matter."""
    codes: dict[str, str] = {}
    for e in ctx.container.event_store.load(order_id):
        if e.event_type == "OrderSentToErp":
            codes = dict(e.payload.get("line_item_codes") or {})
    return codes


@strawberry.type
class GlobalSearchResultType:
    """One match from the top-nav "Search or ask" box's literal search (BE-03).
    `entityType` is "order" | "connection" | "subsidiary" | "reseller" | "conflict" —
    the frontend already knows each entity's own route, so this carries only the id,
    not a server-built URL."""

    entity_type: str
    id: str
    title: str
    subtitle: str


@strawberry.type
class NotificationType:
    delivery_id: str
    tenant_id: str
    endpoint_id: str
    order_id: str
    event_type: str
    occurred_at: str
    status: str
    attempts: int
    last_response: str | None


@strawberry.type
class ErpRouteType:
    erp_instance_id: str
    erp_company_id: str


@strawberry.type
class MoneyType:
    # str, not float (known gap, architect review 2026-10-04): internal Money/TaxRate
    # are Decimal-exact; float can't represent 19.99 exactly, and a client doing its own
    # arithmetic on this field would inherit that error even though every computation
    # inside the platform stays exact end to end.
    amount: str
    currency: str


@strawberry.type
class OperatorOrderLineType:
    product_key: str
    quantity: float
    unit_of_measure: str
    line_id: str
    kind: str
    unit_price: MoneyType | None
    line_total: MoneyType | None
    shipped_quantity: float
    delivered_quantity: float
    invoiced_quantity: float
    scheduled_date: str | None
    order_id: strawberry.Private[str] = ""

    @strawberry.field(
        description="The ERP's own item identifier for this line (as opposed to "
        "productKey, the portal's own code) — null if this order was never actually "
        "submitted to the ERP (observed, not yet sent) or predates this being captured."
    )
    def erp_item_code(self, info: Info[GraphQLContext, None]) -> str | None:
        return _latest_line_item_codes(info.context, self.order_id).get(self.line_id)


@strawberry.type
class OperatorTimelineEntryType:
    status: str
    occurred_at: str


@strawberry.type
class OperatorPartiesType:
    end_customer_name: str
    ship_to: str
    subsidiary_id: str
    quote_id: str


@strawberry.type
class OperatorOrder:
    order_id: str
    tenant_id: str
    client_reference: str
    status: str
    owning_erp_instance_id: str | None
    erp_order_id: str | None
    lines: list[OperatorOrderLineType]
    timeline: list[OperatorTimelineEntryType]
    subtotal: MoneyType | None
    fulfillment_status: str  # UNFULFILLED | PARTIALLY_FULFILLED | FULFILLED (ADR-0014)
    delivery_status: str  # NOT_DELIVERED | PARTIALLY_DELIVERED | DELIVERED (FR-D3)
    invoice_status: str  # NOT_INVOICED | PARTIALLY_INVOICED | INVOICED
    parties: OperatorPartiesType
    # BE-07: `status` above stays the raw OrderState; the admin UI's own five-value model
    # (confirmed|waiting|rejected|closed|held) is a server-computed view of it plus whether
    # an open conflict is blocking this order (see `_display_status` in schema.py) — cheap
    # (no event-stream read), so eager like every other field here.
    display_status: str
    # Broader than "has an open conflict" (rejected/held/waiting, or an undelivered
    # update — see `_has_problem` in schema.py and ui/src/data/orders/types.ts's own
    # comment on this field).
    has_problem: bool
    # The owning ERP instance's display label, or null if there is none yet — a single
    # cheap lookup, not the event-stream read `events`/`lines.erpItemCode` need.
    connection_label: str | None
    # BE-04: True when `client_reference` is the ERP's own order id/number standing in for
    # a PO number, not a real reseller PO — only possible for an order adopted straight
    # from the ERP, never one submitted through the normal reseller flow.
    client_reference_is_erp_native: bool

    @strawberry.field(
        description="This order's narrative timeline (received/checked/sent/status "
        "reads/webhook deliveries/refusals), in order. Loads the order's full event "
        "history plus every webhook delivery for it — ask for it on the detail page, "
        "never in a list."
    )
    def events(self, info: Info[GraphQLContext, None]) -> list[TimelineEvent]:
        ctx = info.context
        events = list(ctx.container.event_store.load(self.order_id))
        # ponytail: one full scan of every delivery, every call — same tradeoff as
        # `_owning_info`/`_held_order_counts` in schema.py. Fine at this data volume;
        # add a by-order-id query if delivery volume ever makes it matter.
        deliveries = [
            d for d in ctx.container.webhook_deliveries.list_all() if d.order_id == self.order_id
        ]
        reseller = ctx.container.resellers.get(TenantId(self.tenant_id))
        reseller_name = reseller.name if reseller is not None else self.tenant_id
        erp_instance = (
            ctx.container.erp_instances.get(ErpInstanceId(self.owning_erp_instance_id))
            if self.owning_erp_instance_id
            else None
        )
        endpoint_urls = {
            str(ep.endpoint_id): ep.url
            for ep in ctx.container.webhook_endpoints.list_by_tenant(TenantId(self.tenant_id))
        }
        return build_order_timeline(
            events,
            deliveries,
            reseller_name=reseller_name,
            erp_name=erp_instance.erp_type if erp_instance is not None else "",
            connection_label=erp_instance.label if erp_instance is not None else "",
            setup_used=erp_instance.auth_type if erp_instance is not None else "",
            endpoint_urls=endpoint_urls,
        )


@strawberry.input
class OrderFilterInput:
    """BE-07: mirrors `ui/src/data/orders/types.ts`'s `OrderFilter`. `page` is 1-based;
    page size is fixed server-side (`ORDER_PAGE_SIZE` in schema.py), matching the UI's own
    constant, so the client never has to ask for or guess at one."""

    range: str | None = None  # "7d" | "30d" | "90d"
    has_problem: bool | None = None
    q: str | None = None
    status: str | None = None  # one of OperatorOrder.displayStatus's five values
    subsidiary_id: str | None = None
    page: int = 1


@strawberry.type
class OrderPageType:
    items: list[OperatorOrder]
    total: int
    page: int
    page_size: int


@strawberry.type
class ResendOrderUpdateResultType:
    order: OperatorOrder
    delivered: int


@strawberry.type
class ConnectionCheckType:
    """One of the four named checks (BE-12): sign_in | reachable | sending | reading."""

    kind: str
    outcome: str  # passed | failed | not_run
    at: str | None
    note: str | None
    answer_ms: int | None


@strawberry.type
class SecretInfoType:
    """Never the secret itself — only what was captured the moment it was saved (BE-12)."""

    saved_at: str
    saved_by: str
    last4: str | None


@strawberry.type
class OwnChangeType:
    """BE-12: a read projection of this connection's own `InstanceOverride` — one entry per
    overridden field mapping/status rule, all sharing that override's own draft/live state
    (there is no per-change approval, only a per-override one)."""

    id: str
    kind: str  # field_mapping | status_rule
    description: str
    state: str  # live | waiting_for_approval
    updated_at: str
    updated_by: str


@strawberry.type
class RequestLimitType:
    """BE-20: a connection's own max-concurrent-requests setting, and a real (never
    fabricated) count of requests actually in flight right now."""

    max_concurrent: int
    in_use: int


@strawberry.type
class PollingConfigType:
    """BE-20: config that actually drives `ReconcileSweeper`'s cadence for this connection
    — see `ReconcileScheduler`. `open_orders` is a live count, not stored config."""

    open_orders: int
    batch_size: int
    every_minutes: int
    older_than_days: int
    older_every_hours: int


@strawberry.type
class SignInInviteType:
    """BE-19: matches the Connect wizard's own fixture shape
    (`ui/src/data/connections/types.ts`'s `SignInInvite`) — `email`/`expiresAt` only;
    the token itself never leaves the email it was sent in."""

    email: str
    expires_at: str


@strawberry.type
class ErpInstanceType:
    erp_instance_id: str
    erp_type: str
    label: str
    base_url: str
    credentials: JSON  # generic non-secret params — never the secret itself
    # AuthType name (NONE, BASIC, ...). Lets the edit form ask for the right secret.
    auth_type: str
    status: str
    secret_ref: str
    has_webhook_secret: bool
    # Derived from the adapter registry at read time (ADR-0021), never stored — whether
    # this erp_type has working delivery code, not just a erp_instance row.
    has_adapter: bool
    # ADR-0022: what `hasAdapter` alone can't say — whether this erp_type's mapping is
    # NEEDS_MAPPING (genuinely actionable on the Mapping page), MAPPING_IN_PROGRESS,
    # AWAITING_ADAPTER (already approved, waiting for the generated code to land), or
    # ADAPTER_READY (same fact as `hasAdapter`, spelled out for display).
    mapping_status: str
    # BE-12 additions — see `ErpInstance.health`/`ErpInstanceService.run_checks` for how
    # these are computed; `ownChanges`/`typeVersion` read the BE-08/17 type-document state.
    health: str  # working | cant_sign_in | unreachable | paused (no "not_live" yet, see report)
    checks: list[ConnectionCheckType]
    secret_info: SecretInfoType | None
    environment: str  # production | sandbox
    since: str | None
    timeout_seconds: float | None
    type_version: int
    own_changes: list[OwnChangeType]
    # BE-09: which subsidiary already routes to this connection, if any — a connection
    # belongs to at most one (`subsidiary_routes_connection_uq`), so pickers can filter
    # to unowned connections without a separate query per row.
    owning_subsidiary_id: str | None
    # BE-20:
    request_limit: RequestLimitType
    polling: PollingConfigType


# ---------- BE-05: Connect wizard draft persistence ----------


@strawberry.type
class ConnectionDraftType:
    draft_id: str
    type_id: str
    reached_step: int
    name: str
    address: str
    environment: str | None
    # {method, loginUrl, appId, secretExpiresOn} — never the secret itself (SECURITY-12);
    # kept as JSON rather than a nested type since this module only stores/returns it.
    sign_in: JSON
    secret_info: SecretInfoType | None
    # The wizard's own `ConnectionSubsidiary[]` shape, stored and returned as-is.
    subsidiaries: JSON
    mapping: str


@strawberry.input
class ConnectionDraftSignInInput:
    method: str
    login_url: str
    app_id: str
    secret_expires_on: str | None = None
    # Odoo's JSON-RPC login needs a database name (BE-33) — unused for an erp_type whose
    # auth can't be verified this way (NetSuite's OAuth1, auth_type "NONE").
    database: str | None = None


@strawberry.input
class ConnectionDraftPatchInput:
    type_id: str | None = None
    name: str | None = None
    address: str | None = None
    environment: str | None = None
    sign_in: ConnectionDraftSignInInput | None = None
    subsidiaries: JSON | None = None
    mapping: str | None = None


# ---------- BE-18: Connect wizard dry run ----------


@strawberry.type
class DryRunCheckType:
    label: str
    outcome: str  # passed | warning | failed


@strawberry.type
class DryRunReceiveType:
    label: str
    value: str


@strawberry.type
class DryRunResultType:
    checks: list[DryRunCheckType]
    receives: list[DryRunReceiveType]
    request: str


# ---------- BE-18: Request Tester ----------


@strawberry.type
class TesterConnectionType:
    id: str
    label: str
    environment: str  # production | test (sandbox, in the UI's own vocabulary)


@strawberry.type
class SampleOrderType:
    id: str
    label: str


@strawberry.type
class TesterOperationType:
    id: str
    method: str  # GET | POST — "" (JSON_RPC) shown as POST, the wire method every call uses
    name: str
    when: str
    writes: bool


@strawberry.type
class TesterSetupType:
    type_id: str
    connections: list[TesterConnectionType]
    orders: list[SampleOrderType]
    operations: list[TesterOperationType]


@strawberry.type
class UrlSegmentType:
    text: str
    origin: str  # connection | setup | order | secret
    from_: str = strawberry.field(name="from")


@strawberry.type
class RequestPartType:
    name: str
    value: str | None
    comes_from: str


@strawberry.type
class PreparedRequestType:
    operation: TesterOperationType
    url: list[UrlSegmentType]
    sign_in: str
    parts_title: str
    parts: list[RequestPartType]
    headers: list[RequestPartType]
    body: str | None


@strawberry.type
class ResponseValueType:
    key: str
    value: str
    used_for: str | None


@strawberry.type
class RunResultType:
    mode: str  # preview | live
    http_status: int | None
    duration_ms: int | None
    saved_at: str | None
    values: list[ResponseValueType]
    understood: list[DryRunReceiveType]  # same {label, value} shape; reused, not duplicated
    raw: str
    # None on success. Set instead of raising a GraphQL error so a failed send (timeout,
    # 4xx/5xx, Odoo access-denied) still returns a result the UI can show as failed, rather
    # than looking like any other successful run.
    error: str | None = None


@strawberry.type
class ConflictFieldType:
    """One field the platform and the ERP disagree on (ADR-0027) — the data behind the Conflict
    Queue's "Conflicting Fields" column. E.g. field="Quantity · GEAR", platform="5", erp="4"."""

    field: str
    platform: str
    erp: str


@strawberry.type
class OrderConflictType:
    """A delivery that failed or was rejected, waiting for an operator, or already
    resolved/dismissed by one (see Mutation.resolveConflict)."""

    conflict_id: str
    tenant_id: str
    order_id: str
    reason_code: str
    reason: str
    severity: str  # HIGH (the ERP rejected it) | MEDIUM (still being retried)
    status: str  # OPEN | IN_REVIEW | RESOLVED | DISMISSED
    attempts: int
    opened_at: str
    sla_due_at: str
    resolved_at: str | None
    resolution: str | None  # ACCEPT_ERP | ACCEPT_RESELLER | DISMISS - set only by a manual resolve
    resolution_note: str
    # Who manually resolved/dismissed it. None for an open conflict, and also None for
    # one closed by the automatic retry-succeeded path - that's the system acting, not
    # a person.
    resolved_by: str | None
    category: str  # ConflictCategory, e.g. CUSTOMER_ON_HOLD
    # Where the cause came from: RULE (a rule recognised it), AI (suggested by the model), or
    # UNRECOGNISED (neither could say).
    category_source: str
    # The operator who claimed it (Mutation.assignConflict), which also moved it to IN_REVIEW.
    # None while unassigned.
    assigned_to: str | None
    # The fields the platform and the ERP disagree on — empty unless this is a value mismatch.
    conflicting_fields: list[ConflictFieldType]


@strawberry.type
class ConflictGroupType:
    """Open conflicts aggregated by shared cause (BE-06) — one card per (category, cause,
    subsidiary, connection). `groupId` is a deterministic hash of that key, recomputed on
    every read (ADR-0024), never a stored row or a target for a mutation: bulk actions
    take `conflictIds`, never this."""

    group_id: str
    category: str
    label: str
    reason: str
    subsidiary_id: str
    erp_instance_id: str
    order_count: int
    conflict_ids: list[str]
    severity: str
    opened_at: str
    sla_due_at: str
    # Only when every member conflict shares the same assignee; None otherwise, same as
    # an unassigned one.
    owner: str | None
    waiting_for_approval: bool
    conflicts: list[OrderConflictType]


@strawberry.type
class ConnectionIncidentType:
    """A connection-wide problem (BE-06), built on BE-12's `ErpInstance.health`: how many
    open orders are blocked behind a connection that can't sign in or can't be reached."""

    erp_instance_id: str
    erp_instance_label: str
    health: str
    waiting_orders: int


@strawberry.type
class ConflictActionOutcomeType:
    """Result of acting on one conflict id in a bulk action (BE-06). The ids the operator
    is looking at, never a group id — the same anti-staleness reasoning as
    `resendDeadLetters`/`purgeDeadLetters`. One outcome per id; a missing or
    already-closed id is normal, not an error."""

    conflict_id: str
    # RESOLVED | DISMISSED | QUEUED | WAITING_FOR_APPROVAL | NOT_FOUND | ALREADY_CLOSED | FAILED
    status: str
    error: str | None


@strawberry.type
class SeverityRuleType:
    """How urgent one cause is: when the ERP refused the order, and when delivery is retrying."""

    category: str
    label: str
    when_rejected: str  # HIGH | MEDIUM | LOW
    when_retrying: str


@strawberry.type
class ConflictExplanationType:
    """A plain-English summary of one conflict. `text` is set when a summary was written;
    otherwise `unavailable` says why there isn't one."""

    text: str | None
    unavailable: str | None


@strawberry.type
class WebhookEndpointType:
    endpoint_id: str
    name: str
    url: str
    event_types: list[str] | None  # null = subscribed to every dispatchable event
    is_active: bool
    auth_type: str  # how we authenticate to this URL: NONE, API_KEY_HEADER, BEARER_TOKEN, BASIC
    # Health, beyond is_active (BE-10) — derived from this endpoint's WebhookDelivery rows.
    failing: bool  # at least one delivery currently retrying or exhausted (FAILED)
    queued: int  # deliveries currently RETRYING (awaiting Service Bus redelivery)
    last_response: str | None  # most recent delivery attempt's response/error, if any


@strawberry.type
class WebhookEndpointCreatedType:
    """`signing_secret` is returned once, on creation only. See WebhookEndpointService."""

    endpoint: WebhookEndpointType
    signing_secret: str


@strawberry.type
class WebhookTestResultType:
    """One live test send to a reseller's endpoint (BE-10's connection test)."""

    ok: bool
    status_code: int | None
    error: str | None
    millis: float


@strawberry.type
class ErpFieldType:
    key: str
    label: str
    hint: str
    target: str
    secret: bool


@strawberry.type
class ErpTypeType:
    code: str
    name: str
    auth_type: str
    fields: list[ErpFieldType]


@strawberry.type
class BindingType:
    binding_id: str
    tenant_id: str
    erp_instance_id: str
    erp_customer_id: str
    status: str


@strawberry.type
class ResellerType:
    tenant_id: str
    name: str
    webhook_urls: list[str]
    status: str  # "active" | "paused"
    contact_email: str | None


@strawberry.type
class LocationType:
    id: str
    name: str


@strawberry.type
class SubsidiaryProblemType:
    """One reason a subsidiary needs attention. `count` is set only for "held"."""

    kind: str  # "held" | "waiting"
    count: int | None = None


@strawberry.type
class SubsidiaryType:
    subsidiary_id: str
    name: str
    country: str
    language: str
    # BE-09 additions, below.
    time_zone: str
    currency: str
    location: LocationType | None
    status: str  # "receiving" | "paused" — derived, see schema._subsidiary_status_and_problems
    problems: list[SubsidiaryProblemType]
    erp_route: ErpRouteType | None
    # The one pending `subsidiary_move` request for this subsidiary, if any (BE-01's
    # primitive, surfaced here so the UI's approval banner has real data — see
    # schema._pending_moves).
    pending_request: ApprovalRequestType | None


@strawberry.type
class ErpCompanyType:
    """One ERP company already assigned to a connection (BE-09's "where its orders go"
    picker). There is no live directory to browse: no adapter fetches a company list
    from NetSuite/Odoo/SAP, and a connection belongs to at most one subsidiary
    (`subsidiary_routes_connection_uq`), so this is always 0 or 1 item — the company the
    connection's one subsidiary already uses, if any.

    `channel`/`division` exist here for the form's SAP sales-area shape only and are
    always None today: the real SAP adapter (`sap_adapter.fetch_partner_orders`) stamps
    `erp_company_id` as `SalesOrganization` alone, and `QuoteService.find_subsidiary`
    matches that string exactly, so encoding a channel/division into it would silently
    break real inbound SAP order matching — this was deliberately not done, see BE-09's
    report."""

    id: str
    channel: str | None
    division: str | None
    used_by_subsidiary_id: str
    used_by_subsidiary_name: str


@strawberry.type
class ResellerUsageEntryType:
    tenant_id: str
    reseller_name: str
    erp_customer_id: str | None
    orders_30_days: int


@strawberry.type
class SubsidiaryResellerUsageType:
    total: int
    top: list[ResellerUsageEntryType]


@strawberry.type
class ApprovalRequestType:
    """BE-01: a pending/decided approve-reject request. `kind`/`subjectId` name what's
    being approved ("erp_type_draft"/the erp_type, "subsidiary_move"/the subsidiary_id);
    `payload` is that kind's own detail (e.g. the draft version, or the requested route)."""

    approval_id: str
    kind: str
    subject_id: str
    payload: JSON
    status: str
    requested_by: str
    requested_at: str
    decided_by: str | None
    decided_at: str | None
    note: str | None


@strawberry.type
class QuoteLineType:
    product_key: str
    name: str
    kind: str
    unit_price: MoneyType
    unit_of_measure: str
    tax_code: str | None
    tax_rate: float | None
    line_discount: MoneyType | None


@strawberry.type
class QuoteType:
    quote_id: str
    tenant_id: str
    subsidiary_id: str
    end_customer_name: str
    ship_to: str
    currency: str
    valid_from: str
    valid_until: str
    routed_to_erp_instance_id: str
    status: str
    lines: list[QuoteLineType]


@strawberry.type
class PurchaseOrderLineType:
    """One PO line as extracted (BE-14's PO-in). `product_key` is null and `matched` is
    false whenever the model couldn't tie this line to one of the reseller's own quoted
    products — the operator picks by hand instead of the draft guessing."""

    product_key: str | None
    description: str
    quantity: str
    confidence: int
    matched: bool


@strawberry.type
class PurchaseOrderDraftType:
    """Never persisted — the operator's review screen is the only place this lives until
    they submit (via the existing `submitOrder`) or discard it."""

    quote_id: str | None  # null = couldn't tell which quote; the operator picks one
    po_number: str
    lines: list[PurchaseOrderLineType]
    warnings: list[str]


@strawberry.input
class QuoteLineInput:
    product_key: str
    name: str
    unit_price: float
    kind: str = "PHYSICAL"
    unit_of_measure: str = ""
    tax_code: str | None = None
    tax_rate: float | None = None
    tax_inclusive: bool = False
    line_discount: float | None = None


@strawberry.input
class OrderLineRequestInput:
    """One line of a reseller's order against an issued quote — quantity only, since the
    quote already fixed the price. `submitOrder` prices it from the matching quote line."""

    product_key: str
    quantity: float


@strawberry.type
class OrderEventType:
    """The raw event stream for one order — the developer/event-sourcing view. Not a
    projection: this is exactly what's in the `events` table, in order."""

    event_type: str
    version: int
    occurred_at: str
    correlation_id: str | None
    payload: JSON


# --- ERP field-mapping proposer (operator "ERP mapping" tab) ---
@strawberry.type
class CanonicalSchemaType:
    name: str
    field_count: int


@strawberry.type
class MappingEntryType:
    erp_field: str
    canonical_field: str
    sample_data: str
    confidence: int  # 0-100; treat below ~95 as something to check by hand


@strawberry.type
class MappingJobType:
    job_id: str
    erp_name: str
    status: str  # PENDING | PROCESSING | DONE | FAILED
    mapping: list[MappingEntryType]  # empty until status is DONE (or if nothing matched)
    error: str | None
    adapter_run_id: str | None  # set once the mapping has been approved & handed off
    created_at: str
    schema_name: str | None  # null when the canonical fields were pasted for this job only
    sample_files: list[str]  # filenames of the ERP exports attached to this job


@strawberry.type
class AdapterRunType:
    """A snapshot of the `erp-agent-service` run that implements an approved mapping."""

    status: str  # PENDING | PROCESSING | DONE | FAILED
    branch: str | None
    pr_url: str | None
    error: str | None


@strawberry.input
class SampleFileInput:
    """One uploaded ERP sample export — the file read client-side into `content`. The
    backend truncates it to a sample before storing (no raw file is kept)."""

    filename: str
    content: str


# --- ERP onboarding probe (fetch samples live instead of a manual file upload) ---
@strawberry.input
class AuthConfigInput:
    """How to authenticate the probe's calls to the new ERP. `auth_type` is one of
    `AuthType`'s values (NONE | API_KEY_HEADER | BASIC | BEARER_TOKEN) — declarative auth
    only; anything needing a handshake or a redirect UI isn't supported here yet, use the
    manual sample-file upload (`submitMapping`) instead. `secret` is write-only: it goes
    straight into Key Vault and is never echoed back."""

    auth_type: str
    params: JSON
    secret: str | None = None


@strawberry.input
class SampleRequestInput:
    """One HTTP call the probe makes to pull a sample of one kind of record (e.g.
    "orders"). `path` is appended to `baseUrl`."""

    label: str
    method: str = "GET"
    path: str = ""
    query_params: JSON = strawberry.field(default_factory=dict)


@strawberry.type
class ProbeSampleType:
    """One `SampleRequestInput`'s outcome. Exactly one of `text`/`error` is set."""

    label: str
    text: str | None
    error: str | None


@strawberry.type
class SuggestedRequestType:
    """One LLM-suggested `SampleRequestInput` — a starting point the operator reviews
    and can edit before firing anything (`probeErpSamples`/`submitMappingFromProbe`)."""

    label: str
    method: str
    path: str


@strawberry.type
class DeadLetterType:
    """One Service Bus message that exhausted its delivery retries. No payload, no
    customer/order data — deliberately thin (see domain/models.py)."""

    id: str
    source: str
    event_id: str
    event_type: str
    stream_id: str
    reason: str | None
    description: str | None
    delivery_count: int
    enqueued_at: str
    dead_lettered_at: str


@strawberry.type
class DeadLetterClusterType:
    """Dead letters grouped by likely shared root cause, with a verdict. Rule-based only
    today (verdict_source is always "RULE") — an AI triage field is separate and lazy,
    like `conflictExplanation`, not part of this list."""

    cluster_id: str
    label: str
    verdict: str  # SAFE_TO_RESEND | NEEDS_HUMAN | PURGE (never PURGE from the rule layer)
    member_ids: list[str]
    verdict_source: str


@strawberry.type
class DeadLetterActionOutcomeType:
    """Result of acting on one dead-letter id. A bulk action returns one of these per id —
    the queue can change between page load and click, so "not found" is normal, not an
    error."""

    dead_letter_id: str
    status: str  # RESENT | PURGED | NOT_FOUND | FAILED
    error: str | None


@strawberry.type
class HealthPointType:
    """One bucket of API traffic signal (Azure Monitor, or a local stand-in) -
    independent of any one dead letter. The UI correlates it with dead-letter timing
    itself, not joined to any message here."""

    timestamp: str
    error_count: int
    total_count: int


@strawberry.type
class InvestigationType:
    """A free-text root-cause explanation for one cluster. `available=False` means no AI
    provider is configured or the call failed - `explanation` is empty in that case, the
    same "unavailable, not an error" shape as the other AI fields on this schema."""

    available: bool
    explanation: str


@strawberry.type
class ResendPurgeRecordType:
    """One row of the audit trail — the thing Service Bus itself doesn't keep once a
    message is resent or purged."""

    record_id: str
    dead_letter_id: str
    source: str
    event_type: str
    action: str  # RESENT | PURGED
    performed_by: str
    performed_at: str
    verdict_at_time: str | None
    bulk: bool


@strawberry.type
class UserType:
    """A back-office account (User Settings page, ADMIN only)."""

    user_id: str
    username: str
    email: str
    first_name: str
    last_name: str
    role: str | None


# --- BE-08: the ERP type document (Field Mapping / Status Rules / Error Handling) ---


@strawberry.type
class DocumentCheckType:
    id: str
    label: str
    state: str  # pass | fail | waiting
    detail: str | None


@strawberry.type
class DocumentViewType:
    erp_type: str
    version: int
    status: str  # draft | live | retired
    text: str
    changed_lines: list[int]
    changes: list[str]
    checks: list[DocumentCheckType]
    merged_connection_id: str | None
    merged_text: str | None
    merged_changed_lines: list[int]


@strawberry.type
class SaveDocumentResultType:
    saved: bool
    checks: list[DocumentCheckType]
    view: DocumentViewType


@strawberry.type
class FieldMappingType:
    id: str
    direction: str
    target: str
    technical_name: str
    transform: str
    rule: JSON
    missing: JSON | None
    examples: JSON
    connection_id: str | None  # set when this row is one connection's own override
    replaces: str | None  # the type-level mapping id it replaces, when connection_id is set


@strawberry.type
class StatusRuleType:
    id: str
    name: str
    when: JSON
    then: str
    why: str


@strawberry.type
class ErrorRuleType:
    id: str
    match: JSON
    action: str
    reseller_message: str | None
    silent_note: str | None
    built_in: bool


@strawberry.type
class RetryPolicyType:
    schedule_minutes: list[int]
    then_every_minutes: int
    give_up_after_hours: int
    message_path: str


@strawberry.type
class ErrorSettingsType:
    erp_type: str
    rules: list[ErrorRuleType]
    retry: RetryPolicyType


@strawberry.type
class FieldTestResultType:
    value: str | None
    error: str | None


@strawberry.type
class ExampleRunType:
    example_id: str
    actual: str | None
    passed: bool


@strawberry.type
class StatusTrialTraceType:
    rule_id: str
    outcome: str  # matched | no_match | not_checked


@strawberry.type
class StatusTrialType:
    outcome: str
    matched_rule_id: str | None
    trace: list[StatusTrialTraceType]


# --- BE-13: Field Mapping chat ---
@strawberry.input
class ChatHistoryEntryInput:
    role: str  # "user" | "assistant"
    text: str


@strawberry.type
class ProposedFieldChangeType:
    field_id: str
    target: str
    old_transform: str
    old_rule: JSON
    new_transform: str
    new_rule: JSON
    why: str
    confidence: int


@strawberry.type
class ChatProposalReplyType:
    """Exactly one of `change`/`clarification` is set — a change to review, or a question
    to ask back. `baseVersion` is the document's version at propose time — carry it
    straight through to `applyFieldMappingChatChange` rather than re-querying it, or the
    stale-version guard compares the document to itself and never rejects anything."""

    change: ProposedFieldChangeType | None
    clarification: str | None
    base_version: int


# --- BE-02: Connection-level chat (its own field overrides) ---
@strawberry.type
class ProposedFieldOverrideType:
    field_key: str
    target: str
    old_transform: str
    old_rule: JSON
    new_transform: str
    new_rule: JSON
    why: str
    confidence: int


@strawberry.type
class OverrideExampleCheckType:
    label: str
    passed: bool


@strawberry.type
class ConnectionOverrideReplyType:
    """Exactly one of `change`/`clarification` is set, same as `ChatProposalReplyType`.
    `baseToken` is the override's current `updatedAt` (or null) at propose time — carry it
    straight through to `applyConnectionFieldOverride` rather than re-querying it, so the
    stale check compares against the moment the proposal was actually made."""

    change: ProposedFieldOverrideType | None
    clarification: str | None
    base_token: str | None
    overrides_live_change: bool
    example_checks: list[OverrideExampleCheckType]
