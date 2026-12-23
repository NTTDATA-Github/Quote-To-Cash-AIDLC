/*
 * Orders: one method per future operator GraphQL operation. `fixtureOrdersApi` serves the
 * fictional samples from an in-memory store until the backend lands; `graphqlOrdersApi`
 * (see bottom) calls the real one, selected by `VITE_DATA_SOURCE` (see `../dataSource`).
 */
import { graphqlRequest } from "@/api/client";
import {
  ERP_INSTANCES_QUERY,
  type ErpInstance,
  OPERATOR_ORDER_QUERY,
  OPERATOR_ORDERS_QUERY,
  type OperatorOrder,
  RESELLERS_QUERY,
  type Reseller,
  RETRY_DELIVERY_MUTATION,
  SUBSIDIARIES_QUERY,
  type Subsidiary,
} from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError, respond } from "../client";
import { usesGraphql } from "../dataSource";
import type { Id } from "../types";
import { buildOrderFixtures, endpointsFor, FIXTURE_NOW, subsidiaryList } from "./fixtures";
import type {
  Named,
  OrderDetail,
  OrderEvent,
  OrderFilter,
  OrderLine,
  OrderPage,
  OrderRange,
  OrderStatus,
  OrderSummary,
  ResendResult,
} from "./types";

export const PAGE_SIZE = 25;

export interface OrdersApi {
  orders: (filter: OrderFilter) => Promise<OrderPage>;
  order: (id: Id) => Promise<OrderDetail>;
  subsidiaries: () => Promise<Named[]>;
  /** Sends the latest status to every endpoint of the reseller again. */
  resendUpdate: (orderId: Id) => Promise<ResendResult>;
  /** Retries one failed delivery of an update now, instead of at its next scheduled attempt. */
  retryDelivery: (input: { orderId: Id; eventId: Id; endpointId: Id }) => Promise<OrderDetail>;
}

const RANGE_DAYS: Record<OrderRange, number> = { "7d": 7, "30d": 30, "90d": 90 };

const store = { orders: buildOrderFixtures() };

function find(id: Id): OrderDetail {
  const found = store.orders.find((o) => o.id === id);
  if (!found) throw new NotFoundError("Order");
  return found;
}

function summary(o: OrderDetail): OrderSummary {
  const failed = o.events.some((e) => e.kind === "update_sent" && e.deliveries.some((d) => d.state === "failed"));
  return {
    id: o.id,
    number: o.number,
    status: o.status,
    reseller: o.reseller,
    subsidiary: o.subsidiary,
    receivedAt: o.receivedAt,
    hasProblem: o.status === "rejected" || o.status === "held" || o.status === "waiting" || failed,
  };
}

function matches(o: OrderDetail, f: OrderFilter): boolean {
  if (f.range) {
    const since = new Date(FIXTURE_NOW).getTime() - RANGE_DAYS[f.range] * 86_400_000;
    if (new Date(o.receivedAt).getTime() < since) return false;
  }
  if (f.problem && !summary(o).hasProblem) return false;
  if (f.status && o.status !== f.status) return false;
  if (f.subsidiary && o.subsidiary.id !== f.subsidiary) return false;
  if (f.q) {
    const q = f.q.toLowerCase();
    const haystack = [o.number, o.id, o.erpOrderNumber ?? "", o.resellerName].join(" ").toLowerCase();
    if (!haystack.includes(q)) return false;
  }
  return true;
}

function listPage(filter: OrderFilter): OrderPage {
  const all = store.orders.filter((o) => matches(o, filter)).map(summary);
  const pages = Math.max(1, Math.ceil(all.length / PAGE_SIZE));
  const page = Math.min(Math.max(1, filter.page ?? 1), pages);
  return {
    items: all.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE),
    total: all.length,
    page,
    pageSize: PAGE_SIZE,
  };
}

function detail(o: OrderDetail): OrderDetail {
  return { ...o, hasProblem: summary(o).hasProblem };
}

export const fixtureOrdersApi: OrdersApi = {
  orders: async (filter) => respond(listPage(filter)),
  order: async (id) => respond(detail(find(id))),
  subsidiaries: () => respond(subsidiaryList),

  resendUpdate: async (orderId) => {
    const order = find(orderId);
    if (order.status === "waiting" || order.status === "held") {
      throw new RejectedError("There is no status to resend yet. The order hasn't been accepted by the ERP.");
    }
    const at = new Date().toISOString();
    const endpoints = endpointsFor(order.reseller.id);
    order.events.push({
      id: `${order.id}-resend-${String(order.events.length)}`,
      kind: "update_sent",
      at,
      status: order.status,
      deliveries: endpoints.map((e) => ({
        endpointId: e.id,
        endpoint: e.url,
        state: "delivered",
        at,
        attempts: 1,
      })),
    });
    return respond({ order: detail(order), delivered: endpoints.length });
  },

  retryDelivery: async ({ orderId, eventId, endpointId }) => {
    const order = find(orderId);
    const event = order.events.find((e) => e.id === eventId);
    if (event?.kind !== "update_sent") throw new NotFoundError("Update");
    const delivery = event.deliveries.find((d) => d.endpointId === endpointId);
    if (!delivery) throw new NotFoundError("Delivery");
    if (delivery.state === "delivered") throw new RejectedError("This update was already delivered.");
    delivery.state = "delivered";
    delivery.at = new Date().toISOString();
    delivery.attempts += 1;
    delete delivery.httpStatus;
    delete delivery.nextAttemptAt;
    return respond(detail(order));
  },
};

// ---------- GraphQL implementation ----------

function request<TData>(query: string, variables: Record<string, unknown> = {}): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

// The backend's OrderState has no "held" equivalent, and folds CANCELLED in with
// REJECTED (both are terminal, un-fulfilled) - this console's finer-grained status model
// predates this wiring. ponytail: lossy mapping, revisit if "held" needs its own signal.
function mapStatus(s: string): OrderStatus {
  switch (s) {
    case "CONFIRMED":
      return "confirmed";
    case "CLOSED":
      return "closed";
    case "REJECTED":
    case "CANCELLED":
      return "rejected";
    default:
      // SUBMITTED | VALIDATED | ACCEPTED | SENT_TO_ERP | RETRYING: still in flight.
      return "waiting";
  }
}

interface Lookups {
  resellerName: Map<Id, string>;
  subsidiaryName: Map<Id, string>;
  erpInstance: Map<Id, { label: string; erpType: string }>;
}

async function loadLookups(): Promise<Lookups> {
  const [{ resellers }, { subsidiaries }, { erpInstances }] = await Promise.all([
    request<{ resellers: Reseller[] }>(RESELLERS_QUERY),
    request<{ subsidiaries: Subsidiary[] }>(SUBSIDIARIES_QUERY),
    request<{ erpInstances: ErpInstance[] }>(ERP_INSTANCES_QUERY),
  ]);
  return {
    resellerName: new Map(resellers.map((r) => [r.tenantId, r.name])),
    subsidiaryName: new Map(subsidiaries.map((s) => [s.subsidiaryId, s.name])),
    erpInstance: new Map(erpInstances.map((e) => [e.erpInstanceId, { label: e.label, erpType: e.erpType }])),
  };
}

function toSummary(o: OperatorOrder, lookups: Lookups): OrderSummary {
  const status = mapStatus(o.status);
  const resellerName = lookups.resellerName.get(o.tenantId) ?? o.tenantId;
  const subsidiaryId = o.parties.subsidiaryId;
  return {
    id: o.orderId,
    number: o.clientReference || o.orderId,
    status,
    reseller: { id: o.tenantId, name: resellerName, shortName: resellerName },
    subsidiary: { id: subsidiaryId, name: lookups.subsidiaryName.get(subsidiaryId) ?? subsidiaryId },
    receivedAt: o.timeline[0]?.occurredAt ?? FIXTURE_NOW,
    // The fixture also flags a failed webhook delivery; the real API has no such
    // per-delivery signal here (see notifications), so this is status alone. ponytail.
    hasProblem: status === "rejected" || status === "waiting",
  };
}

function matchesOrder(o: OperatorOrder, f: OrderFilter, lookups: Lookups): boolean {
  const s = toSummary(o, lookups);
  if (f.range) {
    const since = new Date(FIXTURE_NOW).getTime() - RANGE_DAYS[f.range] * 86_400_000;
    if (new Date(s.receivedAt).getTime() < since) return false;
  }
  if (f.problem && !s.hasProblem) return false;
  if (f.status && s.status !== f.status) return false;
  if (f.subsidiary && o.parties.subsidiaryId !== f.subsidiary) return false;
  if (f.q) {
    const q = f.q.toLowerCase();
    const haystack = [o.clientReference, o.orderId, o.erpOrderId ?? "", s.reseller.name].join(" ").toLowerCase();
    if (!haystack.includes(q)) return false;
  }
  return true;
}

// Line-level reseller/ERP item codes aren't separate fields on the backend yet - both
// columns show the same productKey. ponytail: split out once the ERP item code lands.
function toLine(l: OperatorOrder["lines"][number]): OrderLine {
  return {
    id: l.lineId,
    product: l.productKey,
    resellerCode: l.productKey,
    erpItem: l.productKey,
    ordered: l.quantity,
    shipped: l.shippedQuantity,
    invoiced: l.invoicedQuantity,
  };
}

// The backend's timeline is a flat status history, not the richer per-step event log
// (received/checked/sent/...) the fixture models - each entry becomes a "status_read".
// ponytail: revisit if the backend grows a real event log.
function toEvents(o: OperatorOrder, erpName: string): OrderEvent[] {
  return o.timeline.map((t, i) => ({
    id: `${o.orderId}-tl-${String(i)}`,
    at: t.occurredAt,
    kind: "status_read",
    erpName,
    status: mapStatus(t.status),
    nativeValue: t.status,
  }));
}

function toDetail(o: OperatorOrder, lookups: Lookups): OrderDetail {
  const summary = toSummary(o, lookups);
  const erpInstance = o.owningErpInstanceId ? lookups.erpInstance.get(o.owningErpInstanceId) : undefined;
  const erpName = erpInstance?.erpType ?? "—";
  return {
    ...summary,
    resellerName: summary.reseller.name,
    connection: { id: o.owningErpInstanceId ?? "", name: erpInstance?.label ?? "—" },
    erpName,
    erpOrderNumber: o.erpOrderId,
    events: toEvents(o, erpName),
    lines: o.lines.map(toLine),
  };
}

export const graphqlOrdersApi: OrdersApi = {
  orders: async (filter) => {
    const [{ orders }, lookups] = await Promise.all([
      request<{ orders: OperatorOrder[] }>(OPERATOR_ORDERS_QUERY),
      loadLookups(),
    ]);
    const all = orders.filter((o) => matchesOrder(o, filter, lookups));
    const pages = Math.max(1, Math.ceil(all.length / PAGE_SIZE));
    const page = Math.min(Math.max(1, filter.page ?? 1), pages);
    return {
      items: all.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((o) => toSummary(o, lookups)),
      total: all.length,
      page,
      pageSize: PAGE_SIZE,
    };
  },

  order: async (id) => {
    const [{ order }, lookups] = await Promise.all([
      request<{ order: OperatorOrder | null }>(OPERATOR_ORDER_QUERY, { orderId: id }),
      loadLookups(),
    ]);
    if (!order) throw new NotFoundError("Order");
    return toDetail(order, lookups);
  },

  subsidiaries: async () => {
    const { subsidiaries } = await request<{ subsidiaries: Subsidiary[] }>(SUBSIDIARIES_QUERY);
    return subsidiaries.map((s) => ({ id: s.subsidiaryId, name: s.name }));
  },

  // The backend's retryDelivery retries the ERP push as a whole; it has no per-reseller-
  // webhook granularity (eventId/endpointId) to resend just one delivery, so both methods
  // below call the same mutation and report it against every known endpoint. ponytail:
  // split once a per-endpoint resend mutation exists server-side.
  resendUpdate: async (orderId) => {
    const [, lookups] = await Promise.all([
      request<{ retryDelivery: boolean }>(RETRY_DELIVERY_MUTATION, { orderId }),
      loadLookups(),
    ]);
    const { order } = await request<{ order: OperatorOrder | null }>(OPERATOR_ORDER_QUERY, {
      orderId,
    });
    if (!order) throw new NotFoundError("Order");
    const delivered = endpointsFor(order.tenantId).length || 1;
    return { order: toDetail(order, lookups), delivered };
  },

  retryDelivery: async ({ orderId }) => {
    await request<{ retryDelivery: boolean }>(RETRY_DELIVERY_MUTATION, { orderId });
    const [{ order }, lookups] = await Promise.all([
      request<{ order: OperatorOrder | null }>(OPERATOR_ORDER_QUERY, { orderId }),
      loadLookups(),
    ]);
    if (!order) throw new NotFoundError("Order");
    return toDetail(order, lookups);
  },
};

export const ordersApi: OrdersApi = usesGraphql ? graphqlOrdersApi : fixtureOrdersApi;
