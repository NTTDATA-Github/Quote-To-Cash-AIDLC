/*
 * Resellers: which subsidiaries they buy from, their quotes and where we send updates.
 * Each method becomes one operator GraphQL operation; until then `fixtureApi` serves
 * fictional samples from memory.
 */
import {
  BINDINGS_QUERY,
  type Binding as AdminBinding,
  CREATE_BINDING_MUTATION,
  EXTRACT_PURCHASE_ORDER_MUTATION,
  PAUSE_RESELLER_MUTATION,
  PAUSE_WEBHOOK_ENDPOINT_MUTATION,
  type PurchaseOrderDraft as AdminPurchaseOrderDraft,
  type Quote as AdminQuote,
  QUOTES_QUERY,
  REGISTER_RESELLER_WEBHOOK_MUTATION,
  REMOVE_BINDING_MUTATION,
  RENAME_RESELLER_MUTATION,
  RESELLERS_QUERY,
  type Reseller as AdminReseller,
  RESUME_RESELLER_MUTATION,
  RESUME_WEBHOOK_ENDPOINT_MUTATION,
  SEND_QUOTE_EMAIL_MUTATION,
  SET_RESELLER_CONTACT_EMAIL_MUTATION,
  SUBMIT_ORDER_MUTATION,
  TEST_WEBHOOK_ENDPOINT_MUTATION,
  WEBHOOK_ENDPOINTS_QUERY,
  type WebhookEndpoint as AdminWebhookEndpoint,
} from "@/api/queries/admin";
import { graphqlRequest } from "@/api/client";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError, respond } from "@/data/client";
import { usesGraphql } from "@/data/dataSource";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import type { SubsidiarySummary } from "@/data/subsidiaries/types";
import type { Id } from "@/data/types";
import { blankToNull, newId } from "@/lib/ids";
import { resellerFixtures, type ResellerRecord } from "./fixtures";
import {
  MAX_ENDPOINTS,
  type BuysFrom,
  type Endpoint,
  type EndpointState,
  type OrderChannels,
  type Quote,
  type QuoteInput,
  type QuoteStatus,
  type RegisteredReseller,
  type RegisterResellerInput,
  type ResellerDetail,
  type ResellerProblem,
  type ResellerStatus,
  type ResellerSummary,
  type TestResult,
  type UpdateType,
} from "./types";

interface EndpointRef {
  resellerId: Id;
  endpointId: Id;
}

export interface ResellersApi {
  resellers: () => Promise<ResellerSummary[]>;
  reseller: (id: Id) => Promise<ResellerDetail>;
  setResellerPaused: (input: { id: Id; paused: boolean }) => Promise<ResellerDetail>;
  setCustomerId: (input: {
    resellerId: Id;
    subsidiaryId: Id;
    erpCustomerId: string | null;
  }) => Promise<ResellerDetail>;
  addBuysFrom: (input: {
    resellerId: Id;
    subsidiaryId: Id;
    erpCustomerId: string | null;
  }) => Promise<ResellerDetail>;
  /** Sends a signed test update to a saved endpoint. */
  testEndpoint: (ref: EndpointRef) => Promise<TestResult>;
  /** Sends a test update to a URL that isn't saved yet, while registering. */
  testUrl: (url: string) => Promise<TestResult>;
  updateEndpoint: (input: EndpointRef & { url: string }) => Promise<ResellerDetail>;
  setEndpointPaused: (input: EndpointRef & { paused: boolean }) => Promise<ResellerDetail>;
  addEndpoint: (input: { resellerId: Id; url: string }) => Promise<ResellerDetail>;
  issueQuote: (input: QuoteInput) => Promise<ResellerDetail>;
  setUpdateTypes: (input: { resellerId: Id; updateTypes: UpdateType[] }) => Promise<ResellerDetail>;
  register: (input: RegisterResellerInput) => Promise<RegisteredReseller>;
  /** BE-14's quote-out: emails the quote's summary to the reseller's contact address. */
  sendQuoteEmail: (quoteId: Id) => Promise<boolean>;
  /** BE-14's PO-in: a reviewable draft extracted from an uploaded PO PDF — never a
   * submitted order. `pdfBase64` has no `data:` prefix. */
  extractPurchaseOrder: (input: {
    resellerId: Id;
    filename: string;
    pdfBase64: string;
  }) => Promise<AdminPurchaseOrderDraft>;
  /** Confirming a reviewed PO draft: the same `submitOrder` the rest of the app uses,
   * still priced only from the quote, never from the PO. */
  submitOrder: (input: {
    quoteId: Id;
    clientReference: string;
    lines: { productKey: string; quantity: number }[];
  }) => Promise<{ orderId: string; status: string }>;
}

// ---------- Fixture implementation ----------

const store = {
  resellers: structuredClone(resellerFixtures),
  /** What a paused endpoint goes back to when resumed. */
  beforePause: new Map<Id, EndpointState>(),
};

const RESELLER_ID = /^tnt_[a-z0-9_]+$/;

function record(id: Id): ResellerRecord {
  const found = store.resellers.find((r) => r.id === id);
  if (!found) throw new NotFoundError("Reseller");
  return found;
}

function endpointOf(r: ResellerRecord, id: Id): Endpoint {
  const found = r.endpoints.find((e) => e.id === id);
  if (!found) throw new NotFoundError("Endpoint");
  return found;
}

function buysFromOf(r: ResellerRecord, subsidiaryId: Id): BuysFrom {
  const found = r.buysFrom.find((b) => b.subsidiaryId === subsidiaryId);
  if (!found) throw new NotFoundError("Subsidiary");
  return found;
}

function assertHttps(url: string) {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new RejectedError("Use a full https:// address.");
  }
  if (parsed.protocol !== "https:") throw new RejectedError("Use a full https:// address.");
}

function problems(r: ResellerRecord): ResellerProblem[] {
  const out: ResellerProblem[] = [];
  const failing = r.endpoints.filter((e) => e.state.kind === "failing").length;
  if (failing > 0) out.push({ kind: "endpoint_failing", count: failing });
  if (r.buysFrom.length === 0 || r.buysFrom.some((b) => b.erpCustomerId === null)) {
    out.push({ kind: "setup_missing" });
  }
  return out;
}

function toSummary(r: ResellerRecord): ResellerSummary {
  return {
    id: r.id,
    name: r.name,
    status: r.status,
    subsidiaryCount: r.buysFrom.length,
    problems: problems(r),
  };
}

function toDetail(r: ResellerRecord): ResellerDetail {
  return {
    ...toSummary(r),
    contactEmail: r.contactEmail,
    buysFrom: r.buysFrom,
    endpoints: r.endpoints,
    signingSecretEnding: r.signingSecretEnding,
    quotes: r.quotes,
    updateTypes: r.updateTypes,
    channels: r.channels,
  };
}

async function subsidiaryRef(subsidiaryId: Id): Promise<Omit<BuysFrom, "erpCustomerId">> {
  const all = await subsidiariesApi.subsidiaries();
  const s = all.find((x) => x.id === subsidiaryId);
  if (!s) throw new NotFoundError("Subsidiary");
  if (s.connectionId === null || s.connectionName === null) {
    throw new RejectedError(`${s.name} has no ERP connection yet — set one up before adding resellers.`);
  }
  return {
    subsidiaryId: s.id,
    subsidiaryName: s.name,
    connectionId: s.connectionId,
    connectionName: s.connectionName,
  };
}

function randomHex(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}

function newEndpoint(url: string): Endpoint {
  return {
    id: newId("ep"),
    url,
    state: { kind: "delivering", deliveredPercent7Days: 100, lastUpdateAt: null },
  };
}

function testAnswer(state: EndpointState | null, url: string): TestResult {
  if (new URL(url).hostname.endsWith(".invalid")) return { ok: false, answer: null, millis: 0 };
  if (state?.kind === "failing") return { ok: false, answer: state.answer, millis: 412 };
  return { ok: true, answer: 200, millis: 142 };
}

export const fixtureApi: ResellersApi = {
  resellers: async () => respond(store.resellers.map(toSummary)),
  reseller: async (id) => respond(toDetail(record(id))),

  setResellerPaused: async ({ id, paused }) => {
    const r = record(id);
    r.status = paused ? "paused" : "active";
    return respond(toDetail(r));
  },

  setCustomerId: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const r = record(resellerId);
    buysFromOf(r, subsidiaryId).erpCustomerId = blankToNull(erpCustomerId?.trim());
    return respond(toDetail(r));
  },

  addBuysFrom: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const r = record(resellerId);
    if (r.buysFrom.some((b) => b.subsidiaryId === subsidiaryId)) {
      throw new RejectedError("They already buy from this subsidiary.");
    }
    const ref = await subsidiaryRef(subsidiaryId);
    r.buysFrom.push({ ...ref, erpCustomerId: blankToNull(erpCustomerId?.trim()) });
    return respond(toDetail(r));
  },

  testEndpoint: async ({ resellerId, endpointId }) => {
    const e = endpointOf(record(resellerId), endpointId);
    const state = e.state.kind === "paused" ? (store.beforePause.get(e.id) ?? null) : e.state;
    return respond(testAnswer(state, e.url));
  },

  testUrl: async (url) => {
    assertHttps(url);
    return respond(testAnswer(null, url));
  },

  updateEndpoint: async ({ resellerId, endpointId, url }) => {
    assertHttps(url);
    const r = record(resellerId);
    endpointOf(r, endpointId).url = url;
    return respond(toDetail(r));
  },

  setEndpointPaused: async ({ resellerId, endpointId, paused }) => {
    const r = record(resellerId);
    const e = endpointOf(r, endpointId);
    if (paused && e.state.kind !== "paused") {
      store.beforePause.set(e.id, e.state);
      e.state = { kind: "paused", queued: e.state.kind === "failing" ? e.state.queued : 0 };
    } else if (!paused && e.state.kind === "paused") {
      e.state = store.beforePause.get(e.id) ?? {
        kind: "delivering",
        deliveredPercent7Days: 100,
        lastUpdateAt: null,
      };
      store.beforePause.delete(e.id);
    }
    return respond(toDetail(r));
  },

  addEndpoint: async ({ resellerId, url }) => {
    assertHttps(url);
    const r = record(resellerId);
    if (r.endpoints.length >= MAX_ENDPOINTS) throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    r.endpoints.push(newEndpoint(url));
    return respond(toDetail(r));
  },

  issueQuote: async ({ resellerId, subsidiaryId, product, unitPrice, currency, validUntil }) => {
    const r = record(resellerId);
    const from = buysFromOf(r, subsidiaryId);
    if (!(unitPrice > 0)) throw new RejectedError("The unit price must be more than 0.");
    r.quotes.unshift({
      id: `qot_${randomHex(6)}`,
      subsidiaryId,
      subsidiaryName: from.subsidiaryName,
      product,
      unitPrice,
      currency,
      validUntil,
      status: "issued",
    });
    return respond(toDetail(r));
  },

  setUpdateTypes: async ({ resellerId, updateTypes }) => {
    const r = record(resellerId);
    r.updateTypes = updateTypes;
    return respond(toDetail(r));
  },

  register: async (input) => {
    if (!RESELLER_ID.test(input.id)) {
      throw new RejectedError("Reseller IDs use lowercase letters, digits and _, and start with tnt_.");
    }
    if (store.resellers.some((r) => r.id === input.id)) {
      throw new RejectedError(`The reseller ID ${input.id} is already taken.`);
    }
    if (input.endpoints.length > MAX_ENDPOINTS) throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    input.endpoints.forEach(assertHttps);
    const buysFrom = await Promise.all(
      input.buysFrom.map(async (b) => ({
        ...(await subsidiaryRef(b.subsidiaryId)),
        erpCustomerId: blankToNull(b.erpCustomerId?.trim()),
      })),
    );
    const apiKey = input.orderApi ? `o2c_key_${randomHex(20)}` : null;
    const signingSecret = `whsec_${randomHex(24)}`;
    const added: ResellerRecord = {
      id: input.id,
      name: input.name,
      contactEmail: input.contactEmail,
      status: "active",
      buysFrom,
      endpoints: input.endpoints.map(newEndpoint),
      signingSecretEnding: signingSecret.slice(-4),
      quotes: [],
      updateTypes: input.updateTypes,
      channels: {
        api: apiKey ? { clientId: input.id, keyEnding: apiKey.slice(-4) } : null,
        files: input.orderFiles ? "Not set up yet" : null,
        autoCreate: { on: false, afterCleanOrders: 10 },
      },
    };
    store.resellers.push(added);
    return respond({
      reseller: toDetail(added),
      apiKey,
      signingSecrets: added.endpoints.map((e) => ({ url: e.url, secret: signingSecret })),
    });
  },

  sendQuoteEmail: async (quoteId) => {
    const r = store.resellers.find((x) => x.quotes.some((q) => q.id === quoteId));
    if (!r) throw new NotFoundError("Quote");
    if (!r.contactEmail) throw new RejectedError(`${r.name} has no contact email on file.`);
    return respond(true);
  },

  extractPurchaseOrder: async ({ resellerId }) => {
    const r = record(resellerId);
    const quote = r.quotes.find((q) => q.status === "issued");
    if (!quote) {
      throw new RejectedError(`${r.name} has no currently valid quote to match a PO against.`);
    }
    return respond({
      quoteId: quote.id,
      poNumber: `PO-${randomHex(4).toUpperCase()}`,
      lines: [
        {
          productKey: quote.product,
          description: quote.product,
          quantity: "1",
          confidence: 90,
          matched: true,
        },
      ],
      warnings: [],
    });
  },

  submitOrder: async ({ quoteId }) => {
    const r = store.resellers.find((x) => x.quotes.some((q) => q.id === quoteId));
    const quote = r?.quotes.find((q) => q.id === quoteId);
    if (!quote) throw new NotFoundError("Quote");
    quote.status = "accepted";
    return respond({ orderId: `ord_${randomHex(6)}`, status: "SENT_TO_ERP" });
  },
};

// ---------- GraphQL implementation ----------

function request<TData>(query: string, variables: Record<string, unknown> = {}): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

// The real backend's webhook event_types are per-endpoint strings from
// DISPATCHABLE_EVENT_TYPES (domain/models.py), not the UI's per-reseller UpdateType enum.
// needs_correction has no backend equivalent — dropped, never sent.
const EVENT_TYPE_MAP: Record<UpdateType, string | null> = {
  confirmed: "OrderConfirmed",
  shipped: "ShipmentRecorded",
  invoiced: "InvoiceRecorded",
  cancelled: "OrderCancelled",
  needs_correction: null,
};

function toBackendEventTypes(types: UpdateType[]): string[] {
  return types.map((t) => EVENT_TYPE_MAP[t]).filter((t): t is string => t !== null);
}

const REVERSE_EVENT_TYPE_MAP: Record<string, UpdateType> = {
  OrderConfirmed: "confirmed",
  ShipmentRecorded: "shipped",
  InvoiceRecorded: "invoiced",
  OrderCancelled: "cancelled",
};

/** Display-only union of what any endpoint actually subscribes to (event_types is
 * per-endpoint on the real backend) — null on any endpoint means "every event". */
function toUpdateTypesGql(endpoints: AdminWebhookEndpoint[]): UpdateType[] {
  if (endpoints.length === 0) return [];
  if (endpoints.some((e) => e.eventTypes === null)) return ["confirmed", "shipped", "invoiced", "cancelled"];
  const set = new Set<UpdateType>();
  for (const e of endpoints) {
    for (const t of e.eventTypes ?? []) {
      const mapped = REVERSE_EVENT_TYPE_MAP[t];
      if (mapped) set.add(mapped);
    }
  }
  return [...set];
}

// ADR-0008: no reseller Order API, file-upload channel or auto-create — resellers are
// reached only through outbound webhooks. This is the decided, permanent state, not a gap.
const DECIDED_CHANNELS: OrderChannels = {
  api: null,
  files: null,
  autoCreate: { on: false, afterCleanOrders: 0 },
};

function activeBindings(bindings: AdminBinding[], tenantId: Id): AdminBinding[] {
  return bindings.filter((b) => b.tenantId === tenantId && b.status !== "REMOVED");
}

function toBuysFromGql(binding: AdminBinding, subsidiaries: SubsidiarySummary[]): BuysFrom | null {
  const sub = subsidiaries.find((s) => s.connectionId === binding.erpInstanceId);
  if (!sub || sub.connectionId === null || sub.connectionName === null) return null;
  return {
    subsidiaryId: sub.id,
    subsidiaryName: sub.name,
    connectionId: sub.connectionId,
    connectionName: sub.connectionName,
    erpCustomerId: binding.erpCustomerId || null,
  };
}

// `failing`/`queued` are the backend's current aggregate state (see schema.py's
// endpoint_to_gql); `since`, the retry schedule and the 7-day delivery rate aren't
// knowable from it (no per-delivery history or backoff formula exists — see dispatch.py).
function answerFromLastResponse(lastResponse: string | null): number | null {
  const m = lastResponse ? /^HTTP (\d+)$/.exec(lastResponse) : null;
  return m ? Number(m[1]) : null;
}

function toEndpointGql(e: AdminWebhookEndpoint): Endpoint {
  const state: EndpointState = !e.isActive
    ? { kind: "paused", queued: e.queued }
    : e.failing
      ? {
          kind: "failing",
          since: null,
          answer: answerFromLastResponse(e.lastResponse),
          queued: e.queued,
          retryEveryMinutes: null,
          nextRetryAt: null,
        }
      : { kind: "delivering", deliveredPercent7Days: null, lastUpdateAt: null };
  return { id: e.endpointId, url: e.url, state };
}

function toQuoteStatusGql(status: string): QuoteStatus {
  if (status === "ACCEPTED") return "accepted";
  if (status === "EXPIRED") return "expired";
  return "issued";
}

function toQuoteGql(q: AdminQuote, subsidiaries: SubsidiarySummary[]): Quote {
  const first = q.lines[0];
  const sub = subsidiaries.find((s) => s.id === q.subsidiaryId);
  return {
    id: q.quoteId,
    subsidiaryId: q.subsidiaryId,
    subsidiaryName: sub?.name ?? q.subsidiaryId,
    product: first?.productKey ?? "",
    unitPrice: first ? Number(first.unitPrice.amount) : 0,
    currency: q.currency,
    validUntil: q.validUntil,
    status: toQuoteStatusGql(q.status),
  };
}

function toProblemsGql(bindings: AdminBinding[], failingEndpoints: number): ResellerProblem[] {
  const out: ResellerProblem[] = [];
  if (failingEndpoints > 0) out.push({ kind: "endpoint_failing", count: failingEndpoints });
  if (bindings.length === 0 || bindings.some((b) => !b.erpCustomerId)) out.push({ kind: "setup_missing" });
  return out;
}

async function loadAll(): Promise<{ resellers: AdminReseller[]; bindings: AdminBinding[] }> {
  const [{ resellers }, { bindings }] = await Promise.all([
    request<{ resellers: AdminReseller[] }>(RESELLERS_QUERY),
    request<{ bindings: AdminBinding[] }>(BINDINGS_QUERY),
  ]);
  return { resellers, bindings };
}

async function fetchEndpoints(tenantId: Id): Promise<AdminWebhookEndpoint[]> {
  const { webhookEndpoints } = await request<{ webhookEndpoints: AdminWebhookEndpoint[] }>(
    WEBHOOK_ENDPOINTS_QUERY,
    { tenantId },
  );
  return webhookEndpoints;
}

function endpointOfGql(endpoints: AdminWebhookEndpoint[], endpointId: Id): AdminWebhookEndpoint {
  const found = endpoints.find((e) => e.endpointId === endpointId);
  if (!found) throw new NotFoundError("Endpoint");
  return found;
}

export const graphqlApi: ResellersApi = {
  resellers: async () => {
    const { resellers, bindings } = await loadAll();
    return Promise.all(
      resellers.map(async (r) => {
        const endpoints = await fetchEndpoints(r.tenantId);
        const mine = activeBindings(bindings, r.tenantId);
        return {
          id: r.tenantId,
          name: r.name,
          status: r.status as ResellerStatus,
          subsidiaryCount: mine.length,
          problems: toProblemsGql(mine, endpoints.filter((e) => e.failing).length),
        };
      }),
    );
  },

  reseller: async (id) => {
    const [{ resellers, bindings }, endpoints, subsidiaries, { quotes }] = await Promise.all([
      loadAll(),
      fetchEndpoints(id),
      subsidiariesApi.subsidiaries(),
      request<{ quotes: AdminQuote[] }>(QUOTES_QUERY),
    ]);
    const r = resellers.find((x) => x.tenantId === id);
    if (!r) throw new NotFoundError("Reseller");
    const mine = activeBindings(bindings, id);
    const buysFrom = mine.map((b) => toBuysFromGql(b, subsidiaries)).filter((b): b is BuysFrom => b !== null);
    return {
      id: r.tenantId,
      name: r.name,
      status: r.status as ResellerStatus,
      subsidiaryCount: buysFrom.length,
      problems: toProblemsGql(mine, endpoints.filter((e) => e.failing).length),
      contactEmail: r.contactEmail,
      buysFrom,
      endpoints: endpoints.map(toEndpointGql),
      signingSecretEnding: null,
      quotes: quotes.filter((q) => q.tenantId === id).map((q) => toQuoteGql(q, subsidiaries)),
      updateTypes: toUpdateTypesGql(endpoints),
      channels: DECIDED_CHANNELS,
    };
  },

  setResellerPaused: async ({ id, paused }) => {
    await request(paused ? PAUSE_RESELLER_MUTATION : RESUME_RESELLER_MUTATION, { tenantId: id });
    return graphqlApi.reseller(id);
  },

  setCustomerId: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const [{ bindings }, subsidiaries] = await Promise.all([loadAll(), subsidiariesApi.subsidiaries()]);
    const sub = subsidiaries.find((s) => s.id === subsidiaryId);
    if (!sub?.connectionId) throw new NotFoundError("Subsidiary");
    const existing = activeBindings(bindings, resellerId).find((b) => b.erpInstanceId === sub.connectionId);
    if (!existing) throw new NotFoundError("Subsidiary");
    const reseller = await graphqlApi.reseller(resellerId);
    await request(REMOVE_BINDING_MUTATION, { bindingId: existing.bindingId });
    await request(CREATE_BINDING_MUTATION, {
      tenantId: resellerId,
      erpInstanceId: sub.connectionId,
      erpCustomerId: erpCustomerId?.trim() ?? "",
      name: reseller.name,
    });
    return graphqlApi.reseller(resellerId);
  },

  addBuysFrom: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const [reseller, subsidiaries] = await Promise.all([
      graphqlApi.reseller(resellerId),
      subsidiariesApi.subsidiaries(),
    ]);
    if (reseller.buysFrom.some((b) => b.subsidiaryId === subsidiaryId)) {
      throw new RejectedError("They already buy from this subsidiary.");
    }
    const sub = subsidiaries.find((s) => s.id === subsidiaryId);
    if (!sub) throw new NotFoundError("Subsidiary");
    if (sub.connectionId === null) {
      throw new RejectedError(`${sub.name} has no ERP connection yet — set one up before adding resellers.`);
    }
    await request(CREATE_BINDING_MUTATION, {
      tenantId: resellerId,
      erpInstanceId: sub.connectionId,
      erpCustomerId: erpCustomerId?.trim() ?? "",
      name: reseller.name,
    });
    return graphqlApi.reseller(resellerId);
  },

  testEndpoint: async ({ resellerId, endpointId }) => {
    const { testWebhookEndpoint } = await request<{
      testWebhookEndpoint: { ok: boolean; statusCode: number | null; millis: number };
    }>(TEST_WEBHOOK_ENDPOINT_MUTATION, { tenantId: resellerId, endpointId });
    return {
      ok: testWebhookEndpoint.ok,
      answer: testWebhookEndpoint.statusCode,
      millis: testWebhookEndpoint.millis,
    };
  },

  // No mutation tests a URL before it's saved as an endpoint — only a saved endpoint can
  // be tested (testWebhookEndpoint takes an endpointId, not a bare URL).
  testUrl: () => {
    throw new RejectedError(
      "Register the endpoint first — testing an address before it's saved isn't supported yet.",
    );
  },

  // No mutation changes an existing endpoint's URL.
  updateEndpoint: () => {
    throw new RejectedError(
      "Changing an endpoint's address isn't wired to the real backend yet. Remove it and add the new one.",
    );
  },

  setEndpointPaused: async ({ resellerId, endpointId, paused }) => {
    const endpoints = await fetchEndpoints(resellerId);
    endpointOfGql(endpoints, endpointId);
    await request(paused ? PAUSE_WEBHOOK_ENDPOINT_MUTATION : RESUME_WEBHOOK_ENDPOINT_MUTATION, {
      tenantId: resellerId,
      endpointId,
    });
    return graphqlApi.reseller(resellerId);
  },

  addEndpoint: async ({ resellerId, url }) => {
    assertHttps(url);
    const reseller = await graphqlApi.reseller(resellerId);
    if (reseller.endpoints.length >= MAX_ENDPOINTS)
      throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    await request(REGISTER_RESELLER_WEBHOOK_MUTATION, {
      tenantId: resellerId,
      name: new URL(url).hostname,
      url,
      eventTypes:
        toBackendEventTypes(reseller.updateTypes).length > 0
          ? toBackendEventTypes(reseller.updateTypes)
          : null,
      authType: "NONE",
    });
    return graphqlApi.reseller(resellerId);
  },

  // The real backend's issueQuote needs end_customer_name/ship_to/valid_from and
  // multi-line pricing the UI's single-product QuoteInput doesn't collect (ticket's own
  // deferred-to-BE-14 shape mismatch) — refused rather than a lossy fabricated create.
  issueQuote: () => {
    throw new RejectedError("Issuing a quote from here isn't wired to the real backend yet.");
  },

  // No mutation updates an existing endpoint's subscribed event types after creation.
  setUpdateTypes: () => {
    throw new RejectedError("Changing which updates they get isn't wired to the real backend yet.");
  },

  register: async (input) => {
    if (!RESELLER_ID.test(input.id)) {
      throw new RejectedError("Reseller IDs use lowercase letters, digits and _, and start with tnt_.");
    }
    if (input.endpoints.length > MAX_ENDPOINTS) throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    input.endpoints.forEach(assertHttps);
    const subsidiaries = await subsidiariesApi.subsidiaries();
    if (input.buysFrom.length === 0) {
      // createBinding (below) upserts the reseller as a side effect; with no subsidiary
      // to bind yet, renameReseller is the only mutation that creates the reseller row.
      await request(RENAME_RESELLER_MUTATION, { tenantId: input.id, name: input.name });
    }
    for (const b of input.buysFrom) {
      const sub = subsidiaries.find((s) => s.id === b.subsidiaryId);
      if (!sub?.connectionId) throw new NotFoundError("Subsidiary");
      await request(CREATE_BINDING_MUTATION, {
        tenantId: input.id,
        erpInstanceId: sub.connectionId,
        erpCustomerId: b.erpCustomerId?.trim() ?? "",
        name: input.name,
      });
    }
    await request(SET_RESELLER_CONTACT_EMAIL_MUTATION, {
      tenantId: input.id,
      contactEmail: input.contactEmail,
    });
    const eventTypes = toBackendEventTypes(input.updateTypes);
    const signingSecrets = await Promise.all(
      input.endpoints.map(async (url) => {
        const { registerResellerWebhook } = await request<{
          registerResellerWebhook: { signingSecret: string };
        }>(REGISTER_RESELLER_WEBHOOK_MUTATION, {
          tenantId: input.id,
          name: new URL(url).hostname,
          url,
          eventTypes: eventTypes.length > 0 ? eventTypes : null,
          authType: "NONE",
        });
        return { url, secret: registerResellerWebhook.signingSecret };
      }),
    );
    return { reseller: await graphqlApi.reseller(input.id), apiKey: null, signingSecrets };
  },

  sendQuoteEmail: async (quoteId) => {
    const { sendQuoteEmail: ok } = await request<{ sendQuoteEmail: boolean }>(SEND_QUOTE_EMAIL_MUTATION, {
      quoteId,
    });
    return ok;
  },

  extractPurchaseOrder: async ({ resellerId, filename, pdfBase64 }) => {
    const { extractPurchaseOrder } = await request<{ extractPurchaseOrder: AdminPurchaseOrderDraft }>(
      EXTRACT_PURCHASE_ORDER_MUTATION,
      { tenantId: resellerId, filename, pdfBase64 },
    );
    return extractPurchaseOrder;
  },

  submitOrder: async ({ quoteId, clientReference, lines }) => {
    const { submitOrder } = await request<{ submitOrder: { orderId: string; status: string } }>(
      SUBMIT_ORDER_MUTATION,
      { quoteId, clientReference, lines },
    );
    return submitOrder;
  },
};

export const resellersApi: ResellersApi = usesGraphql ? graphqlApi : fixtureApi;
