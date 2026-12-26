export interface ErpInstance {
  erpInstanceId: string;
  erpType: string;
  label: string;
  baseUrl: string;
  credentials: Record<string, string>;
  authType: string;
  status: string;
  secretRef: string;
  hasWebhookSecret: boolean;
  // Derived from the adapter registry (ADR-0021), never stored — whether this erp_type
  // has working delivery code, not just an ERP instance row.
  hasAdapter: boolean;
  // ADR-0022: NEEDS_MAPPING | MAPPING_IN_PROGRESS | AWAITING_ADAPTER | ADAPTER_READY — what
  // hasAdapter alone can't say, e.g. whether a mapping has already been approved and is
  // just waiting on adapter code to land.
  mappingStatus: string;
  health: "working" | "cant_sign_in" | "unreachable" | "not_live" | "paused";
  environment: string;
  typeVersion: number;
  // BE-09: which subsidiary already routes here, if any — a connection belongs to at
  // most one subsidiary, so this is enough to offer only unowned connections in a picker.
  owningSubsidiaryId: string | null;
}

export interface Binding {
  bindingId: string;
  tenantId: string;
  erpInstanceId: string;
  erpCustomerId: string;
  status: string;
}

export interface Money {
  // string, not number: the server sends Decimal-exact money as a string (fixed
  // 2026-10-04 — float couldn't represent e.g. 19.99 exactly). Parse with Number()
  // only for display formatting, never for further arithmetic.
  amount: string;
  currency: string;
}

export interface Subsidiary {
  subsidiaryId: string;
  name: string;
  country: string;
  language: string;
}

export interface Reseller {
  tenantId: string;
  name: string;
  webhookUrls: string[];
  status: string;
  contactEmail: string | null;
}

// The webhook URLs of one reseller, paused ones included, with the auth type (never the secret).
export interface WebhookEndpoint {
  endpointId: string;
  name: string;
  url: string;
  isActive: boolean;
  authType: string;
  eventTypes: string[] | null;
  failing: boolean;
  queued: number;
  lastResponse: string | null;
}

const WEBHOOK_ENDPOINT_FIELDS = /* GraphQL */ `
  endpointId name url isActive authType eventTypes failing queued lastResponse
`;

export interface OperatorOrderLine {
  lineId: string;
  productKey: string;
  quantity: number;
  unitOfMeasure: string;
  kind: string;
  unitPrice: Money | null;
  lineTotal: Money | null;
  shippedQuantity: number;
  deliveredQuantity: number;
  invoicedQuantity: number;
  scheduledDate: string | null;
}

export interface OperatorOrder {
  orderId: string;
  tenantId: string;
  clientReference: string;
  /** True when `clientReference` is the ERP's own order id/number, not the reseller's
   * real PO number — only possible for an order adopted straight from the ERP. */
  clientReferenceIsErpNative: boolean;
  status: string;
  owningErpInstanceId: string | null;
  erpOrderId: string | null;
  lines: OperatorOrderLine[];
  timeline: { status: string; occurredAt: string }[];
  subtotal: Money | null;
  fulfillmentStatus: string;
  deliveryStatus: string;
  invoiceStatus: string;
  parties: { endCustomerName: string; shipTo: string; subsidiaryId: string; quoteId: string };
}

// One field the add/edit ERP instance form asks for. `target` says where the value goes:
// LABEL, BASE_URL, CREDENTIAL (a non-secret parameter) or SECRET (stored, never returned).
export interface ErpField {
  key: string;
  label: string;
  hint: string;
  target: "LABEL" | "BASE_URL" | "CREDENTIAL" | "SECRET";
  secret: boolean;
}

// An ERP type the operator can connect without a developer. The form is built from this.
export interface ErpType {
  code: string;
  name: string;
  authType: string;
  fields: ErpField[];
}

export const ERP_TYPES_QUERY = /* GraphQL */ `
  query ErpTypes {
    erpTypes {
      code
      name
      authType
      fields {
        key
        label
        hint
        target
        secret
      }
    }
  }
`;

export const ERP_INSTANCES_QUERY = /* GraphQL */ `
  query ErpInstances {
    erpInstances {
      erpInstanceId
      erpType
      label
      baseUrl
      credentials
      authType
      status
      secretRef
      hasWebhookSecret
      hasAdapter
      mappingStatus
      health
      environment
      typeVersion
      owningSubsidiaryId
    }
  }
`;

export const BINDINGS_QUERY = /* GraphQL */ `
  query Bindings {
    bindings {
      bindingId
      tenantId
      erpInstanceId
      erpCustomerId
      status
    }
  }
`;

export const SUBSIDIARIES_QUERY = /* GraphQL */ `
  query Subsidiaries {
    subsidiaries {
      subsidiaryId
      name
      country
      language
    }
  }
`;

// BE-09: the richer subsidiary shape the Subsidiaries feature needs (the lean query
// above stays as-is for Orders, which only ever reads id/name).
export interface SubsidiaryProblem {
  kind: "held" | "waiting";
  count: number | null;
}

export interface SubsidiaryFull {
  subsidiaryId: string;
  name: string;
  country: string;
  language: string;
  timeZone: string;
  currency: string;
  location: { id: string; name: string } | null;
  status: "receiving" | "paused";
  problems: SubsidiaryProblem[];
  erpRoute: { erpInstanceId: string; erpCompanyId: string } | null;
  pendingRequest: ApprovalRequest | null;
}

const SUBSIDIARY_FULL_FIELDS = /* GraphQL */ `
  subsidiaryId
  name
  country
  language
  timeZone
  currency
  location { id name }
  status
  problems { kind count }
  erpRoute { erpInstanceId erpCompanyId }
  pendingRequest { approvalId kind subjectId payload status requestedBy requestedAt decidedBy decidedAt note }
`;

export const SUBSIDIARIES_FULL_QUERY = /* GraphQL */ `
  query SubsidiariesFull {
    subsidiaries { ${SUBSIDIARY_FULL_FIELDS} }
  }
`;

export const SUBSIDIARY_QUERY = /* GraphQL */ `
  query SubsidiaryDetail($subsidiaryId: String!) {
    subsidiary(subsidiaryId: $subsidiaryId) { ${SUBSIDIARY_FULL_FIELDS} }
  }
`;

export interface ErpCompany {
  id: string;
  channel: string | null;
  division: string | null;
  usedBySubsidiaryId: string;
  usedBySubsidiaryName: string;
}

export const ERP_INSTANCE_COMPANIES_QUERY = /* GraphQL */ `
  query ErpInstanceCompanies($erpInstanceId: String!) {
    erpInstanceCompanies(erpInstanceId: $erpInstanceId) {
      id
      channel
      division
      usedBySubsidiaryId
      usedBySubsidiaryName
    }
  }
`;

export interface ResellerUsageEntry {
  tenantId: string;
  resellerName: string;
  erpCustomerId: string | null;
  orders30Days: number;
}

export const SUBSIDIARY_RESELLER_USAGE_QUERY = /* GraphQL */ `
  query SubsidiaryResellerUsage($subsidiaryId: String!, $top: Int) {
    subsidiaryResellerUsage(subsidiaryId: $subsidiaryId, top: $top) {
      total
      top {
        tenantId
        resellerName
        erpCustomerId
        orders30Days
      }
    }
  }
`;

export const RESELLERS_QUERY = /* GraphQL */ `
  query Resellers {
    resellers {
      tenantId
      name
      webhookUrls
      status
      contactEmail
    }
  }
`;

export const SET_RESELLER_CONTACT_EMAIL_MUTATION = /* GraphQL */ `
  mutation SetResellerContactEmail($tenantId: String!, $contactEmail: String!) {
    setResellerContactEmail(tenantId: $tenantId, contactEmail: $contactEmail) {
      tenantId
      contactEmail
    }
  }
`;

export const PAUSE_RESELLER_MUTATION = /* GraphQL */ `
  mutation PauseReseller($tenantId: String!) {
    pauseReseller(tenantId: $tenantId) {
      tenantId
      status
    }
  }
`;

export const RESUME_RESELLER_MUTATION = /* GraphQL */ `
  mutation ResumeReseller($tenantId: String!) {
    resumeReseller(tenantId: $tenantId) {
      tenantId
      status
    }
  }
`;

export const ERP_ROUTE_QUERY = /* GraphQL */ `
  query ErpRoute($subsidiaryId: String!) {
    erpRoute(subsidiaryId: $subsidiaryId) {
      erpInstanceId
      erpCompanyId
    }
  }
`;

const OPERATOR_ORDER_FIELDS = /* GraphQL */ `
  orderId
  tenantId
  clientReference
  clientReferenceIsErpNative
  status
  owningErpInstanceId
  erpOrderId
  fulfillmentStatus
  deliveryStatus
  invoiceStatus
  parties { endCustomerName shipTo subsidiaryId quoteId }
  lines {
    lineId productKey quantity unitOfMeasure kind
    unitPrice { amount currency } lineTotal { amount currency }
    shippedQuantity deliveredQuantity invoicedQuantity scheduledDate
  }
  timeline { status occurredAt }
  subtotal { amount currency }
`;

export const OPERATOR_ORDERS_QUERY = /* GraphQL */ `
  query OperatorOrders { orders { ${OPERATOR_ORDER_FIELDS} } }
`;

// BE-07: the admin Orders list's own read — server-side filter/pagination, and the three
// cheap eager fields (displayStatus/hasProblem/connectionLabel) the UI needs, without the
// event-stream read `events`/`lines.erpItemCode` cost (see `orderPage` in schema.py).
export interface OrderFilterInput {
  range?: string;
  hasProblem?: boolean;
  q?: string;
  status?: string;
  subsidiaryId?: string;
  page?: number;
}

export interface OperatorOrderSummary {
  orderId: string;
  tenantId: string;
  clientReference: string;
  clientReferenceIsErpNative: boolean;
  status: string;
  displayStatus: string;
  hasProblem: boolean;
  owningErpInstanceId: string | null;
  erpOrderId: string | null;
  parties: { endCustomerName: string; shipTo: string; subsidiaryId: string; quoteId: string };
  timeline: { status: string; occurredAt: string }[];
}

export interface OrderPage {
  items: OperatorOrderSummary[];
  total: number;
  page: number;
  pageSize: number;
}

const ORDER_SUMMARY_FIELDS = /* GraphQL */ `
  orderId tenantId clientReference clientReferenceIsErpNative status displayStatus hasProblem
  owningErpInstanceId erpOrderId
  parties { endCustomerName shipTo subsidiaryId quoteId }
  timeline { status occurredAt }
`;

export const ORDER_PAGE_QUERY = /* GraphQL */ `
  query OrderPage($filter: OrderFilterInput) {
    orderPage(filter: $filter) {
      items { ${ORDER_SUMMARY_FIELDS} }
      total
      page
      pageSize
    }
  }
`;

export interface OperatorOrderDelivery {
  endpointId: string;
  endpoint: string;
  state: string;
  at: string;
  attempts: number;
  httpStatus: number | null;
  nextAttemptAt: string | null;
}

export interface OperatorOrderTimelineEvent {
  id: string;
  at: string;
  kind: string;
  from: string | null;
  channel: string | null;
  lines: number | null;
  units: number | null;
  summary: string | null;
  erpName: string | null;
  erpOrderNumber: string | null;
  where: string | null;
  setupUsed: string | null;
  request: string | null;
  status: string | null;
  nativeValue: string | null;
  reason: string | null;
  deliveries: OperatorOrderDelivery[] | null;
}

// The order-detail page's own shape: everything `OperatorOrder` has, plus the fields that
// need an event-stream read. Kept off `OPERATOR_ORDER_FIELDS`/`orders` on purpose — that
// field lists every order across every tenant unpaginated (Conflicts' lookup relies on it
// staying cheap), so this fuller shape is requested only for one order at a time.
export interface OperatorOrderDetail extends OperatorOrder {
  displayStatus: string;
  hasProblem: boolean;
  connectionLabel: string | null;
  events: OperatorOrderTimelineEvent[];
  lines: (OperatorOrderLine & { erpItemCode: string | null })[];
}

const OPERATOR_ORDER_DETAIL_FIELDS = /* GraphQL */ `
  ${OPERATOR_ORDER_FIELDS}
  displayStatus
  hasProblem
  connectionLabel
  lines { erpItemCode }
  events {
    id at kind from channel lines units summary
    erpName erpOrderNumber where setupUsed request
    status nativeValue reason
    deliveries { endpointId endpoint state at attempts httpStatus nextAttemptAt }
  }
`;

// Only `ui/src/data/orders/api.ts` (the order-detail page) calls this — safe to carry the
// fuller detail shape; `orders`/`OPERATOR_ORDERS_QUERY` (Conflicts' lookup) stays untouched.
export const OPERATOR_ORDER_QUERY = /* GraphQL */ `
  query OperatorOrder($orderId: String!) { order(orderId: $orderId) { ${OPERATOR_ORDER_DETAIL_FIELDS} } }
`;

export const RESEND_ORDER_UPDATE_MUTATION = /* GraphQL */ `
  mutation ResendOrderUpdate($orderId: String!) {
    resendOrderUpdate(orderId: $orderId) {
      delivered
      order { ${OPERATOR_ORDER_DETAIL_FIELDS} }
    }
  }
`;

export const REGISTER_ERP_INSTANCE_MUTATION = /* GraphQL */ `
  mutation RegisterErpInstance(
    $erpType: String!
    $label: String!
    $baseUrl: String!
    $credentials: JSON!
    $auth: AuthConfigInput!
    $webhookSecretRef: String
  ) {
    registerErpInstance(
      erpType: $erpType
      label: $label
      baseUrl: $baseUrl
      credentials: $credentials
      auth: $auth
      webhookSecretRef: $webhookSecretRef
    ) {
      erpInstanceId
      hasAdapter
      mappingStatus
    }
  }
`;

export const UPDATE_ERP_INSTANCE_MUTATION = /* GraphQL */ `
  mutation UpdateErpInstance(
    $erpInstanceId: String!
    $label: String!
    $baseUrl: String!
    $credentials: JSON!
    $secret: String
  ) {
    updateErpInstance(
      erpInstanceId: $erpInstanceId
      label: $label
      baseUrl: $baseUrl
      credentials: $credentials
      secret: $secret
    ) {
      erpInstanceId
      label
      baseUrl
      status
    }
  }
`;

// Adds a webhook URL for a reseller. `signingSecret` comes back once, so the operator
// must copy it to the reseller straight away.
export const REGISTER_RESELLER_WEBHOOK_MUTATION = /* GraphQL */ `
  mutation RegisterResellerWebhook(
    $tenantId: String!
    $name: String!
    $url: String!
    $eventTypes: [String!]
    $authType: String!
    $authParams: JSON
    $authSecret: String
  ) {
    registerResellerWebhook(
      tenantId: $tenantId
      name: $name
      url: $url
      eventTypes: $eventTypes
      authType: $authType
      authParams: $authParams
      authSecret: $authSecret
    ) {
      endpoint { ${WEBHOOK_ENDPOINT_FIELDS} }
      signingSecret
    }
  }
`;

// A delivery that failed or was rejected, waiting for an operator. View-only for now.
// The kind of problem behind a conflict. Computed by the API from the ERP's message.
export type ConflictCategory =
  | "CUSTOMER_ON_HOLD"
  | "PRODUCT_NOT_FOUND"
  | "PRICE_MISMATCH"
  | "ADDRESS_PROBLEM"
  | "DUPLICATE_ORDER"
  | "ERP_UNREACHABLE"
  | "OTHER";

export interface OrderConflict {
  conflictId: string;
  tenantId: string;
  orderId: string;
  reasonCode: string;
  reason: string;
  severity: "HIGH" | "MEDIUM" | "LOW";
  status: "OPEN" | "IN_REVIEW" | "RESOLVED" | "DISMISSED";
  attempts: number;
  openedAt: string;
  slaDueAt: string;
  resolvedAt: string | null;
  resolution: "ACCEPT_ERP" | "ACCEPT_RESELLER" | "DISMISS" | null;
  resolutionNote: string;
  // Who manually resolved/dismissed it. Null for an open conflict, and also null for
  // one closed by the automatic retry-succeeded path — that's the system, not a person.
  resolvedBy: string | null;
  category: ConflictCategory;
  categorySource: "RULE" | "AI" | "UNRECOGNISED";
  // The operator who claimed it (also moved it to IN_REVIEW). Null while unassigned.
  assignedTo: string | null;
  // Fields the platform and the ERP disagree on — empty unless this is a value mismatch.
  conflictingFields: { field: string; platform: string; erp: string }[];
}

// An AI summary of one conflict. `text` is set when one was written; otherwise `unavailable`
// says why not.
export interface ConflictExplanation {
  text: string | null;
  unavailable: string | null;
}

// How urgent one cause is, by whether the ERP refused the order or delivery is retrying.
export interface SeverityRule {
  category: ConflictCategory;
  label: string;
  whenRejected: "HIGH" | "MEDIUM" | "LOW";
  whenRetrying: "HIGH" | "MEDIUM" | "LOW";
}

export const SEVERITY_RULES_QUERY = /* GraphQL */ `
  query SeverityRules {
    conflictSeverityRules {
      category
      label
      whenRejected
      whenRetrying
    }
  }
`;

export const SET_SEVERITY_RULE_MUTATION = /* GraphQL */ `
  mutation SetSeverityRule($category: String!, $whenRejected: String!, $whenRetrying: String!) {
    setConflictSeverityRule(category: $category, whenRejected: $whenRejected, whenRetrying: $whenRetrying) {
      category
      label
      whenRejected
      whenRetrying
    }
  }
`;

export const CONFLICT_EXPLANATION_QUERY = /* GraphQL */ `
  query ConflictExplanation($conflictId: String!) {
    conflictExplanation(conflictId: $conflictId) {
      text
      unavailable
    }
  }
`;

// The fields every conflict query/mutation selects — kept in one place so they stay in sync.
const CONFLICT_FIELDS = /* GraphQL */ `
  conflictId tenantId orderId reasonCode reason severity status attempts
  openedAt slaDueAt resolvedAt resolution resolutionNote resolvedBy category categorySource
  assignedTo conflictingFields { field platform erp }
`;

export const ORDER_CONFLICTS_QUERY = /* GraphQL */ `
  query OrderConflicts($status: String) {
    orderConflicts(status: $status) { ${CONFLICT_FIELDS} }
  }
`;

export const RESOLVE_CONFLICT_MUTATION = /* GraphQL */ `
  mutation ResolveConflict($conflictId: String!, $resolution: String!, $note: String!) {
    resolveConflict(conflictId: $conflictId, resolution: $resolution, note: $note) { ${CONFLICT_FIELDS} }
  }
`;

export const ASSIGN_CONFLICT_MUTATION = /* GraphQL */ `
  mutation AssignConflict($conflictId: String!) {
    assignConflict(conflictId: $conflictId) { ${CONFLICT_FIELDS} }
  }
`;

export const RETRY_DELIVERY_MUTATION = /* GraphQL */ `
  mutation RetryDelivery($orderId: String!) {
    retryDelivery(orderId: $orderId)
  }
`;

// --- BE-06: cause grouping, bulk resolve/retry, connection incidents ---

export interface ConflictGroup {
  groupId: string;
  category: ConflictCategory;
  label: string;
  reason: string;
  subsidiaryId: string;
  erpInstanceId: string;
  orderCount: number;
  conflictIds: string[];
  severity: "HIGH" | "MEDIUM" | "LOW";
  openedAt: string;
  slaDueAt: string;
  owner: string | null;
  waitingForApproval: boolean;
  conflicts: OrderConflict[];
}

export interface ConnectionIncident {
  erpInstanceId: string;
  erpInstanceLabel: string;
  health: string;
  waitingOrders: number;
}

export interface ConflictActionOutcome {
  conflictId: string;
  // RESOLVED | DISMISSED | QUEUED | WAITING_FOR_APPROVAL | NOT_FOUND | ALREADY_CLOSED | FAILED
  status: string;
  error: string | null;
}

const CONFLICT_GROUP_FIELDS = /* GraphQL */ `
  groupId category label reason subsidiaryId erpInstanceId orderCount conflictIds
  severity openedAt slaDueAt owner waitingForApproval
  conflicts { ${CONFLICT_FIELDS} }
`;

export const CONFLICT_GROUPS_QUERY = /* GraphQL */ `
  query ConflictGroups($status: String) {
    conflictGroups(status: $status) { ${CONFLICT_GROUP_FIELDS} }
  }
`;

// BE-35: the nav badge's count alone - not the full group list above, since this is
// polled every 60s.
export const OPEN_CONFLICT_COUNT_QUERY = /* GraphQL */ `
  query OpenConflictCount {
    openConflictCount
  }
`;

// BE-22: the Resolved tab's history view - same shape as an open group, but sourced
// from conflicts already closed (RESOLVED or DISMISSED) within a trailing window.
export const RESOLVED_CONFLICT_GROUPS_QUERY = /* GraphQL */ `
  query ResolvedConflictGroups($sinceDays: Int) {
    resolvedConflictGroups(sinceDays: $sinceDays) { ${CONFLICT_GROUP_FIELDS} }
  }
`;

export const CONNECTION_INCIDENTS_QUERY = /* GraphQL */ `
  query ConnectionIncidents {
    connectionIncidents {
      erpInstanceId
      erpInstanceLabel
      health
      waitingOrders
    }
  }
`;

const CONFLICT_ACTION_OUTCOME_FIELDS = /* GraphQL */ `conflictId status error`;

export const BULK_RESOLVE_CONFLICTS_MUTATION = /* GraphQL */ `
  mutation BulkResolveConflicts($conflictIds: [String!]!, $resolution: String!, $note: String!) {
    bulkResolveConflicts(conflictIds: $conflictIds, resolution: $resolution, note: $note) {
      ${CONFLICT_ACTION_OUTCOME_FIELDS}
    }
  }
`;

export const BULK_RETRY_CONFLICTS_MUTATION = /* GraphQL */ `
  mutation BulkRetryConflicts($conflictIds: [String!]!) {
    bulkRetryConflicts(conflictIds: $conflictIds) { ${CONFLICT_ACTION_OUTCOME_FIELDS} }
  }
`;

export const WEBHOOK_ENDPOINTS_QUERY = /* GraphQL */ `
  query WebhookEndpoints($tenantId: String!) {
    webhookEndpoints(tenantId: $tenantId) { ${WEBHOOK_ENDPOINT_FIELDS} }
  }
`;

export const TEST_WEBHOOK_ENDPOINT_MUTATION = /* GraphQL */ `
  mutation TestWebhookEndpoint($tenantId: String!, $endpointId: String!) {
    testWebhookEndpoint(tenantId: $tenantId, endpointId: $endpointId) {
      ok
      statusCode
      error
      millis
    }
  }
`;

export const PAUSE_WEBHOOK_ENDPOINT_MUTATION = /* GraphQL */ `
  mutation PauseWebhookEndpoint($tenantId: String!, $endpointId: String!) {
    pauseWebhookEndpoint(tenantId: $tenantId, endpointId: $endpointId) {
      endpointId
      isActive
    }
  }
`;

export const RESUME_WEBHOOK_ENDPOINT_MUTATION = /* GraphQL */ `
  mutation ResumeWebhookEndpoint($tenantId: String!, $endpointId: String!) {
    resumeWebhookEndpoint(tenantId: $tenantId, endpointId: $endpointId) {
      endpointId
      isActive
    }
  }
`;

export const CANCEL_ORDER_MUTATION = /* GraphQL */ `
  mutation CancelOrder($orderId: String!, $reason: String!) {
    cancelOrder(orderId: $orderId, reason: $reason)
  }
`;

export const CREATE_BINDING_MUTATION = /* GraphQL */ `
  mutation CreateBinding(
    $tenantId: String!
    $erpInstanceId: String!
    $erpCustomerId: String!
    $name: String!
  ) {
    createBinding(
      tenantId: $tenantId
      erpInstanceId: $erpInstanceId
      erpCustomerId: $erpCustomerId
      name: $name
    ) {
      bindingId
    }
  }
`;

export const VERIFY_BINDING_MUTATION = /* GraphQL */ `
  mutation VerifyBinding($bindingId: String!) {
    verifyBinding(bindingId: $bindingId) {
      bindingId
      status
    }
  }
`;

export const RENAME_RESELLER_MUTATION = /* GraphQL */ `
  mutation RenameReseller($tenantId: String!, $name: String!) {
    renameReseller(tenantId: $tenantId, name: $name) {
      tenantId
      name
    }
  }
`;

export const SET_ERP_ROUTE_MUTATION = /* GraphQL */ `
  mutation SetErpRoute($subsidiaryId: String!, $erpInstanceId: String!, $erpCompanyId: String!) {
    setErpRoute(subsidiaryId: $subsidiaryId, erpInstanceId: $erpInstanceId, erpCompanyId: $erpCompanyId) {
      subsidiaryId
    }
  }
`;

// A quote an operator issued to a reseller — the reseller then places an order against
// it with submitOrder, each line priced from here. ISSUED = open for an order; ACCEPTED =
// an order has already been placed against it (one quote, one order).
export interface QuoteLine {
  productKey: string;
  name: string;
  kind: string;
  unitPrice: Money;
  unitOfMeasure: string;
}

export interface Quote {
  quoteId: string;
  tenantId: string;
  subsidiaryId: string;
  endCustomerName: string;
  shipTo: string;
  currency: string;
  validFrom: string;
  validUntil: string;
  status: "DRAFT" | "ISSUED" | "EXPIRED" | "ACCEPTED";
  lines: QuoteLine[];
}

const QUOTE_FIELDS = /* GraphQL */ `
  quoteId tenantId subsidiaryId endCustomerName shipTo currency validFrom validUntil status
  lines { productKey name kind unitPrice { amount currency } unitOfMeasure }
`;

export const QUOTES_QUERY = /* GraphQL */ `
  query Quotes { quotes { ${QUOTE_FIELDS} } }
`;

export const ISSUE_QUOTE_MUTATION = /* GraphQL */ `
  mutation IssueQuote(
    $tenantId: String!
    $subsidiaryId: String!
    $endCustomerName: String!
    $shipTo: String!
    $currency: String!
    $validFrom: String!
    $validUntil: String!
    $lines: [QuoteLineInput!]!
  ) {
    issueQuote(
      tenantId: $tenantId
      subsidiaryId: $subsidiaryId
      endCustomerName: $endCustomerName
      shipTo: $shipTo
      currency: $currency
      validFrom: $validFrom
      validUntil: $validUntil
      lines: $lines
    ) { ${QUOTE_FIELDS} }
  }
`;

export const SUBMIT_ORDER_MUTATION = /* GraphQL */ `
  mutation SubmitOrder($quoteId: String!, $clientReference: String!, $lines: [OrderLineRequestInput!]!) {
    submitOrder(quoteId: $quoteId, clientReference: $clientReference, lines: $lines) {
      orderId
      status
    }
  }
`;

// BE-14's quote-out: emails the issued quote's summary to the reseller's contact address.
export const SEND_QUOTE_EMAIL_MUTATION = /* GraphQL */ `
  mutation SendQuoteEmail($quoteId: String!) {
    sendQuoteEmail(quoteId: $quoteId)
  }
`;

// BE-14's PO-in: a reviewable draft extracted from an uploaded PO PDF — never a submitted
// order. `productKey: null` / `matched: false` means the operator must pick the product by
// hand before this line can go into a `submitOrder` call.
export interface PurchaseOrderLine {
  productKey: string | null;
  description: string;
  quantity: string;
  confidence: number;
  matched: boolean;
}

export interface PurchaseOrderDraft {
  quoteId: string | null;
  poNumber: string;
  lines: PurchaseOrderLine[];
  warnings: string[];
}

export const EXTRACT_PURCHASE_ORDER_MUTATION = /* GraphQL */ `
  mutation ExtractPurchaseOrder($tenantId: String!, $filename: String!, $pdfBase64: String!) {
    extractPurchaseOrder(tenantId: $tenantId, filename: $filename, pdfBase64: $pdfBase64) {
      quoteId
      poNumber
      warnings
      lines {
        productKey
        description
        quantity
        confidence
        matched
      }
    }
  }
`;

export const PAUSE_ERP_INSTANCE_MUTATION = /* GraphQL */ `
  mutation PauseErpInstance($erpInstanceId: String!) {
    pauseErpInstance(erpInstanceId: $erpInstanceId) {
      erpInstanceId
      status
    }
  }
`;

export const RESUME_ERP_INSTANCE_MUTATION = /* GraphQL */ `
  mutation ResumeErpInstance($erpInstanceId: String!) {
    resumeErpInstance(erpInstanceId: $erpInstanceId) {
      erpInstanceId
      status
    }
  }
`;

// Pulls in any order placed directly in the ERP (not pushed out from here) and applies
// its current status — the on-demand stand-in for the scheduled reconcile sweep.
export const DISCOVER_ORDERS_MUTATION = /* GraphQL */ `
  mutation DiscoverOrders($erpInstanceId: String!) {
    discoverOrders(erpInstanceId: $erpInstanceId)
  }
`;

// Reachability + auth check against an existing ERP instance's stored base URL/credentials
// (ADR-0021). Unlike probeErpSamples it works for any ERP instance, adapter or not — it's a
// plain "can we reach it", not part of the mapping-onboarding flow.
export const TEST_ERP_ENDPOINT_MUTATION = /* GraphQL */ `
  mutation TestErpEndpoint($erpInstanceId: String!, $path: String!) {
    testErpEndpoint(erpInstanceId: $erpInstanceId, path: $path) {
      label
      text
      error
    }
  }
`;

export const REMOVE_BINDING_MUTATION = /* GraphQL */ `
  mutation RemoveBinding($bindingId: String!) {
    removeBinding(bindingId: $bindingId) {
      bindingId
      status
    }
  }
`;

export const CREATE_SUBSIDIARY_MUTATION = /* GraphQL */ `
  mutation CreateSubsidiary(
    $name: String!
    $country: String!
    $language: String!
    $timeZone: String
    $currency: String
  ) {
    createSubsidiary(
      name: $name
      country: $country
      language: $language
      timeZone: $timeZone
      currency: $currency
    ) {
      subsidiaryId
    }
  }
`;

export interface NotificationDelivery {
  deliveryId: string;
  tenantId: string;
  endpointId: string;
  orderId: string;
  eventType: string;
  occurredAt: string;
  status: string;
  attempts: number;
  lastResponse: string | null;
}

export const NOTIFICATIONS_QUERY = /* GraphQL */ `
  query Notifications {
    notifications {
      deliveryId
      tenantId
      endpointId
      orderId
      eventType
      occurredAt
      status
      attempts
      lastResponse
    }
  }
`;

// A message Service Bus gave up delivering. Read live, not stored — there is no history
// for one beyond what's currently stuck.
export interface DeadLetter {
  id: string;
  source: string;
  eventId: string;
  eventType: string;
  streamId: string;
  reason: string;
  description: string | null;
  deliveryCount: number;
  enqueuedAt: string;
  deadLetteredAt: string;
}

export type ClusterVerdict = "SAFE_TO_RESEND" | "NEEDS_HUMAN" | "PURGE";

export interface DeadLetterCluster {
  clusterId: string;
  label: string;
  verdict: ClusterVerdict;
  memberIds: string[];
  verdictSource: "RULE" | "AI";
}

export interface DeadLetterActionOutcome {
  deadLetterId: string;
  status: "RESENT" | "PURGED" | "NOT_FOUND" | "FAILED";
  error: string | null;
}

export interface ResendPurgeRecord {
  recordId: string;
  deadLetterId: string;
  source: string;
  eventType: string;
  action: "RESENT" | "PURGED";
  performedBy: string;
  performedAt: string;
  verdictAtTime: ClusterVerdict | null;
  bulk: boolean;
}

// Azure Monitor's API traffic signal (or a local stand-in) — its own independent read,
// correlated with dead-letter timing in the UI, never joined server-side. `totalCount`
// is the request volume the errors sit within, so a rate can be shown, not just a count.
export interface HealthPoint {
  timestamp: string;
  errorCount: number;
  totalCount: number;
}

export interface Investigation {
  available: boolean;
  explanation: string;
}

const DEAD_LETTER_FIELDS = `
  id source eventId eventType streamId reason description deliveryCount enqueuedAt deadLetteredAt
`;
const DEAD_LETTER_CLUSTER_FIELDS = `clusterId label verdict memberIds verdictSource`;

export const DEAD_LETTERS_QUERY = /* GraphQL */ `
  query DeadLetters {
    deadLetters { ${DEAD_LETTER_FIELDS} }
  }
`;

export const DEAD_LETTER_CLUSTERS_QUERY = /* GraphQL */ `
  query DeadLetterClusters {
    deadLetterClusters { ${DEAD_LETTER_CLUSTER_FIELDS} }
  }
`;

// Slower, lazier, and smarter than deadLetterClusters — groups by likely meaning, not
// exact string match. Asked for only when the operator opts in.
export const DEAD_LETTER_AI_CLUSTERS_QUERY = /* GraphQL */ `
  query DeadLetterAiClusters {
    deadLetterAiClusters { ${DEAD_LETTER_CLUSTER_FIELDS} }
  }
`;

export const DEAD_LETTER_HISTORY_QUERY = /* GraphQL */ `
  query DeadLetterHistory {
    deadLetterHistory {
      recordId
      deadLetterId
      source
      eventType
      action
      performedBy
      performedAt
      verdictAtTime
      bulk
    }
  }
`;

export const INTEGRATION_HEALTH_QUERY = /* GraphQL */ `
  query IntegrationHealth {
    integrationHealth {
      timestamp
      errorCount
      totalCount
    }
  }
`;

export const INTEGRATION_HEALTH_SOURCE_QUERY = /* GraphQL */ `
  query IntegrationHealthSource {
    integrationHealthSource
  }
`;

// A lazy, operator-initiated explanation for one cluster — like deadLetterAiClusters,
// asked for only on an explicit "Investigate" click, never during first paint.
export const INVESTIGATE_DEAD_LETTER_CLUSTER_QUERY = /* GraphQL */ `
  query InvestigateDeadLetterCluster($ids: [String!]!, $label: String!, $verdict: String!) {
    investigateDeadLetterCluster(ids: $ids, label: $label, verdict: $verdict) {
      available
      explanation
    }
  }
`;

export const RESEND_DEAD_LETTERS_MUTATION = /* GraphQL */ `
  mutation ResendDeadLetters($ids: [String!]!, $verdictAtTime: String, $bulk: Boolean) {
    resendDeadLetters(ids: $ids, verdictAtTime: $verdictAtTime, bulk: $bulk) {
      deadLetterId
      status
      error
    }
  }
`;

export const PURGE_DEAD_LETTERS_MUTATION = /* GraphQL */ `
  mutation PurgeDeadLetters($ids: [String!]!, $verdictAtTime: String, $bulk: Boolean) {
    purgeDeadLetters(ids: $ids, verdictAtTime: $verdictAtTime, bulk: $bulk) {
      deadLetterId
      status
      error
    }
  }
`;

// --- User Settings (ADMIN only) ---

export type BackOfficeRole = "ADMIN" | "INTEGRATION" | "ORDER_OPS";

export interface AdminUser {
  userId: string;
  username: string;
  email: string;
  firstName: string;
  lastName: string;
  role: BackOfficeRole | null;
}

export const USERS_QUERY = /* GraphQL */ `
  query Users {
    users {
      userId
      username
      email
      firstName
      lastName
      role
    }
  }
`;

export const CREATE_USER_MUTATION = /* GraphQL */ `
  mutation CreateUser(
    $username: String!
    $email: String!
    $firstName: String!
    $lastName: String!
    $password: String!
    $role: String!
  ) {
    createUser(
      username: $username
      email: $email
      firstName: $firstName
      lastName: $lastName
      password: $password
      role: $role
    ) {
      userId
      username
      email
      firstName
      lastName
      role
    }
  }
`;

export const REMOVE_USER_MUTATION = /* GraphQL */ `
  mutation RemoveUser($userId: String!) {
    removeUser(userId: $userId)
  }
`;

export const SET_USER_ROLE_MUTATION = /* GraphQL */ `
  mutation SetUserRole($userId: String!, $role: String!) {
    setUserRole(userId: $userId, role: $role)
  }
`;

// --- BE-13: Field Mapping chat (real extraction) ---

export interface ProposedFieldChange {
  fieldId: string;
  target: string;
  oldTransform: string;
  oldRule: Record<string, unknown>;
  newTransform: string;
  newRule: Record<string, unknown>;
  why: string;
  confidence: number;
}

export interface ChatProposalReply {
  change: ProposedFieldChange | null;
  clarification: string | null;
  /** The document's version at propose time — send this straight back to
   * `applyFieldMappingChatChange`, never re-queried, or the stale-version guard compares
   * the document to itself and never rejects anything. */
  baseVersion: number;
}

export const PROPOSE_FIELD_MAPPING_CHANGE_MUTATION = /* GraphQL */ `
  mutation ProposeFieldMappingChange(
    $erpType: String!
    $message: String!
    $fieldId: String
    $history: [ChatHistoryEntryInput!]
  ) {
    proposeFieldMappingChange(
      erpType: $erpType
      message: $message
      fieldId: $fieldId
      history: $history
    ) {
      change {
        fieldId
        target
        oldTransform
        oldRule
        newTransform
        newRule
        why
        confidence
      }
      clarification
      baseVersion
    }
  }
`;

export const APPLY_FIELD_MAPPING_CHAT_CHANGE_MUTATION = /* GraphQL */ `
  mutation ApplyFieldMappingChatChange(
    $erpType: String!
    $fieldId: String!
    $newTransform: String!
    $newRule: JSON!
    $baseVersion: Int!
  ) {
    applyFieldMappingChatChange(
      erpType: $erpType
      fieldId: $fieldId
      newTransform: $newTransform
      newRule: $newRule
      baseVersion: $baseVersion
    ) {
      saved
      view {
        version
      }
    }
  }
`;

// --- BE-02: Connection-level chat (its own field overrides, real extraction) ---

export interface ProposedFieldOverride {
  fieldKey: string;
  target: string;
  oldTransform: string;
  oldRule: Record<string, unknown>;
  newTransform: string;
  newRule: Record<string, unknown>;
  why: string;
  confidence: number;
}

export interface OverrideExampleCheck {
  label: string;
  passed: boolean;
}

export interface ConnectionOverrideReply {
  change: ProposedFieldOverride | null;
  clarification: string | null;
  /** The override's current `updatedAt` (or null) at propose time — send this straight
   * back to `applyConnectionFieldOverride`, never re-queried, same reasoning as
   * `ChatProposalReply.baseVersion` above. */
  baseToken: string | null;
  /** True when the current override is already live — accepting this still only writes a
   * new draft (BE-17), so the live one keeps applying to real orders until this draft is
   * itself approved again. */
  overridesLiveChange: boolean;
  exampleChecks: OverrideExampleCheck[];
}

export const PROPOSE_CONNECTION_FIELD_OVERRIDE_MUTATION = /* GraphQL */ `
  mutation ProposeConnectionFieldOverride(
    $erpType: String!
    $erpInstanceId: String!
    $connectionName: String!
    $message: String!
    $history: [ChatHistoryEntryInput!]
  ) {
    proposeConnectionFieldOverride(
      erpType: $erpType
      erpInstanceId: $erpInstanceId
      connectionName: $connectionName
      message: $message
      history: $history
    ) {
      change {
        fieldKey
        target
        oldTransform
        oldRule
        newTransform
        newRule
        why
        confidence
      }
      clarification
      baseToken
      overridesLiveChange
      exampleChecks {
        label
        passed
      }
    }
  }
`;

export const APPLY_CONNECTION_FIELD_OVERRIDE_MUTATION = /* GraphQL */ `
  mutation ApplyConnectionFieldOverride(
    $erpType: String!
    $erpInstanceId: String!
    $fieldKey: String!
    $newTransform: String!
    $newRule: JSON!
    $baseToken: String
  ) {
    applyConnectionFieldOverride(
      erpType: $erpType
      erpInstanceId: $erpInstanceId
      fieldKey: $fieldKey
      newTransform: $newTransform
      newRule: $newRule
      baseToken: $baseToken
    )
  }
`;

// --- BE-18: Connect wizard dry run + Request Tester ---

export interface DryRunResultReply {
  checks: { label: string; outcome: string }[];
  receives: { label: string; value: string }[];
  request: string;
}

export const DRY_RUN_CONNECTION_DRAFT_MUTATION = /* GraphQL */ `
  mutation DryRunConnectionDraft($erpType: String!, $address: String!) {
    dryRunConnectionDraft(erpType: $erpType, address: $address) {
      checks {
        label
        outcome
      }
      receives {
        label
        value
      }
      request
    }
  }
`;

// --- BE-05: Connect wizard draft persistence; BE-25: "Go live" ---

export interface ConnectionDraftReply {
  draftId: string;
  typeId: string;
  reachedStep: number;
  name: string;
  address: string;
  environment: string | null;
  signIn: {
    method: string;
    loginUrl: string;
    appId: string;
    database: string | null;
    secretExpiresOn: string | null;
  };
  secretInfo: { savedAt: string; savedBy: string; last4: string | null } | null;
  subsidiaries: { id: string; name: string; erpCompany: Record<string, unknown> }[];
  mapping: string;
}

const CONNECTION_DRAFT_FIELDS = /* GraphQL */ `
  draftId
  typeId
  reachedStep
  name
  address
  environment
  signIn
  secretInfo { savedAt savedBy last4 }
  subsidiaries
  mapping
`;

export const CONNECTION_DRAFT_QUERY = /* GraphQL */ `
  query ConnectionDraft($draftId: String!) {
    connectionDraft(draftId: $draftId) { ${CONNECTION_DRAFT_FIELDS} }
  }
`;

export const CREATE_CONNECTION_DRAFT_MUTATION = /* GraphQL */ `
  mutation CreateConnectionDraft($typeId: String!) {
    createConnectionDraft(typeId: $typeId) { ${CONNECTION_DRAFT_FIELDS} }
  }
`;

export const SAVE_CONNECTION_DRAFT_MUTATION = /* GraphQL */ `
  mutation SaveConnectionDraft(
    $draftId: String!
    $patch: ConnectionDraftPatchInput!
    $reachedStep: Int!
  ) {
    saveConnectionDraft(draftId: $draftId, patch: $patch, reachedStep: $reachedStep) {
      ${CONNECTION_DRAFT_FIELDS}
    }
  }
`;

export const DELETE_CONNECTION_DRAFT_MUTATION = /* GraphQL */ `
  mutation DeleteConnectionDraft($draftId: String!) {
    deleteConnectionDraft(draftId: $draftId)
  }
`;

export const TEST_CONNECTION_DRAFT_SIGN_IN_MUTATION = /* GraphQL */ `
  mutation TestConnectionDraftSignIn(
    $draftId: String!
    $method: String!
    $loginUrl: String!
    $appId: String!
    $secret: String!
    $secretExpiresOn: String
    $database: String
  ) {
    testConnectionDraftSignIn(
      draftId: $draftId
      method: $method
      loginUrl: $loginUrl
      appId: $appId
      secret: $secret
      secretExpiresOn: $secretExpiresOn
      database: $database
    ) {
      ${CONNECTION_DRAFT_FIELDS}
    }
  }
`;

export const CREATE_CONNECTION_FROM_DRAFT_MUTATION = /* GraphQL */ `
  mutation CreateConnectionFromDraft($draftId: String!) {
    createConnectionFromDraft(draftId: $draftId) {
      erpInstanceId
      erpType
      label
      baseUrl
      credentials
      authType
      status
      environment
      since
      timeoutSeconds
      health
      checks {
        kind
        outcome
        at
        note
        answerMs
      }
      secretInfo {
        savedAt
        savedBy
        last4
      }
      ownChanges {
        id
        kind
        description
        state
        updatedAt
        updatedBy
      }
      typeVersion
    }
  }
`;

export interface ConnectionInstanceReply {
  erpInstanceId: string;
  erpType: string;
  label: string;
  baseUrl: string;
  credentials: Record<string, string>;
  authType: string;
  status: string;
  environment: string;
  since: string | null;
  timeoutSeconds: number | null;
  health: string;
  checks: {
    kind: string;
    outcome: string;
    at: string | null;
    note: string | null;
    answerMs: number | null;
  }[];
  secretInfo: { savedAt: string; savedBy: string; last4: string | null } | null;
  ownChanges: {
    id: string;
    kind: string;
    description: string;
    state: string;
    updatedAt: string;
    updatedBy: string;
  }[];
  typeVersion: number;
}

export const CONNECTION_INSTANCES_QUERY = /* GraphQL */ `
  query ConnectionInstances {
    erpInstances {
      erpInstanceId
      erpType
      label
      baseUrl
      credentials
      authType
      status
      environment
      since
      timeoutSeconds
      health
      checks {
        kind
        outcome
        at
        note
        answerMs
      }
      secretInfo {
        savedAt
        savedBy
        last4
      }
      ownChanges {
        id
        kind
        description
        state
        updatedAt
        updatedBy
      }
      typeVersion
    }
  }
`;

export interface TesterOperationReply {
  id: string;
  method: string;
  name: string;
  when: string;
  writes: boolean;
}

export interface TesterSetupReply {
  typeId: string;
  connections: { id: string; label: string; environment: string }[];
  orders: { id: string; label: string }[];
  operations: TesterOperationReply[];
}

export const TESTER_SETUP_QUERY = /* GraphQL */ `
  query TesterSetup($erpType: String!) {
    testerSetup(erpType: $erpType) {
      typeId
      connections {
        id
        label
        environment
      }
      orders {
        id
        label
      }
      operations {
        id
        method
        name
        when
        writes
      }
    }
  }
`;

export interface PreparedRequestReply {
  operation: TesterOperationReply;
  url: { text: string; origin: string; from: string }[];
  signIn: string;
  partsTitle: string;
  parts: { name: string; value: string | null; comesFrom: string }[];
  headers: { name: string; value: string | null; comesFrom: string }[];
  body: string | null;
}

export const PREPARE_TESTER_REQUEST_QUERY = /* GraphQL */ `
  query PrepareTesterRequest($connectionId: String!, $orderId: String!, $operationId: String!) {
    prepareTesterRequest(connectionId: $connectionId, orderId: $orderId, operationId: $operationId) {
      operation {
        id
        method
        name
        when
        writes
      }
      url {
        text
        origin
        from
      }
      signIn
      partsTitle
      parts {
        name
        value
        comesFrom
      }
      headers {
        name
        value
        comesFrom
      }
      body
    }
  }
`;

export interface RunResultReply {
  mode: string;
  httpStatus: number | null;
  durationMs: number | null;
  savedAt: string | null;
  values: { key: string; value: string; usedFor: string | null }[];
  understood: { label: string; value: string }[];
  raw: string;
  error: string | null;
}

export const RUN_TESTER_REQUEST_MUTATION = /* GraphQL */ `
  mutation RunTesterRequest(
    $connectionId: String!
    $orderId: String!
    $operationId: String!
    $mode: String!
  ) {
    runTesterRequest(connectionId: $connectionId, orderId: $orderId, operationId: $operationId, mode: $mode) {
      mode
      httpStatus
      durationMs
      savedAt
      values {
        key
        value
        usedFor
      }
      understood {
        label
        value
      }
      raw
      error
    }
  }
`;

// --- BE-01: generic approve/reject ---
// `kind`/`subjectId` name what's pending ("erp_type_draft"/the erpType,
// "subsidiary_move"/the subsidiaryId) — see ApprovalActions.tsx for the one component
// that reads/acts on these for both surfaces.
export interface ApprovalRequest {
  approvalId: string;
  kind: string;
  subjectId: string;
  /** That `kind`'s own detail (e.g. `subsidiary_move`'s requested route), snake_case
   * keys exactly as the backend's `ApprovalRequest.payload` stores them. */
  payload: Record<string, unknown>;
  status: "PENDING" | "APPROVED" | "REJECTED";
  requestedBy: string;
  requestedAt: string;
  decidedBy: string | null;
  decidedAt: string | null;
  note: string | null;
}

export const PENDING_APPROVALS_QUERY = /* GraphQL */ `
  query PendingApprovals($kind: String) {
    pendingApprovals(kind: $kind) {
      approvalId
      kind
      subjectId
      payload
      status
      requestedBy
      requestedAt
      decidedBy
      decidedAt
      note
    }
  }
`;

export const APPROVE_REQUEST_MUTATION = /* GraphQL */ `
  mutation ApproveRequest($approvalId: String!) {
    approveRequest(approvalId: $approvalId) {
      approvalId
      status
      decidedBy
      decidedAt
    }
  }
`;

export const REJECT_REQUEST_MUTATION = /* GraphQL */ `
  mutation RejectRequest($approvalId: String!, $note: String) {
    rejectRequest(approvalId: $approvalId, note: $note) {
      approvalId
      status
      decidedBy
      decidedAt
    }
  }
`;

export const REQUEST_SUBSIDIARY_MOVE_MUTATION = /* GraphQL */ `
  mutation RequestSubsidiaryMove(
    $subsidiaryId: String!
    $erpInstanceId: String!
    $erpCompanyId: String!
    $switchOverOn: String!
    $note: String
  ) {
    requestSubsidiaryMove(
      subsidiaryId: $subsidiaryId
      erpInstanceId: $erpInstanceId
      erpCompanyId: $erpCompanyId
      switchOverOn: $switchOverOn
      note: $note
    ) {
      approvalId
      status
    }
  }
`;

// --- BE-03: top-nav "Search or ask" box, literal search half ---
export interface GlobalSearchResult {
  entityType: "order" | "connection" | "subsidiary" | "reseller" | "conflict";
  id: string;
  title: string;
  subtitle: string;
}

export const GLOBAL_SEARCH_QUERY = /* GraphQL */ `
  query GlobalSearch($query: String!) {
    globalSearch(query: $query) {
      entityType
      id
      title
      subtitle
    }
  }
`;
