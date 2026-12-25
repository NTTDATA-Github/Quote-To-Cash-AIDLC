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
  type OperatorOrderDelivery,
  type OperatorOrderDetail,
  type OperatorOrderSummary,
  type OperatorOrderTimelineEvent,
  ORDER_PAGE_QUERY,
  type OrderFilterInput as GqlOrderFilterInput,
  type OrderPage as GqlOrderPage,
  RESELLERS_QUERY,
  type Reseller,
  RESEND_ORDER_UPDATE_MUTATION,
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
  Delivery,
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
  const failed = o.events.some(
    (e) => e.kind === "update_sent" && e.deliveries.some((d) => d.state === "failed"),
  );
  return {
    id: o.id,
    number: o.number,
    numberIsErpNative: o.numberIsErpNative,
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

// The backend's displayStatus is already one of this console's five UI values
// (see `_display_status` in schema.py), so no client-side mapping is needed.
function toSummary(o: OperatorOrderSummary, lookups: Lookups): OrderSummary {
  const status = o.displayStatus as OrderStatus;
  const resellerName = lookups.resellerName.get(o.tenantId) ?? o.tenantId;
  const subsidiaryId = o.parties.subsidiaryId;
  return {
    id: o.orderId,
    number: o.clientReference || o.orderId,
    numberIsErpNative: o.clientReferenceIsErpNative,
    status,
    reseller: { id: o.tenantId, name: resellerName, shortName: resellerName },
    subsidiary: { id: subsidiaryId, name: lookups.subsidiaryName.get(subsidiaryId) ?? subsidiaryId },
    receivedAt: o.timeline[0]?.occurredAt ?? FIXTURE_NOW,
    hasProblem: o.hasProblem,
  };
}

function toLine(l: OperatorOrderDetail["lines"][number]): OrderLine {
  return {
    id: l.lineId,
    product: l.productKey,
    resellerCode: l.productKey,
    erpItem: l.erpItemCode ?? l.productKey,
    ordered: l.quantity,
    shipped: l.shippedQuantity,
    invoiced: l.invoicedQuantity,
  };
}

function toDelivery(d: OperatorOrderDelivery): Delivery {
  return {
    endpointId: d.endpointId,
    endpoint: d.endpoint,
    state: d.state as Delivery["state"],
    at: d.at,
    attempts: d.attempts,
    ...(d.httpStatus != null ? { httpStatus: d.httpStatus } : {}),
    ...(d.nextAttemptAt != null ? { nextAttemptAt: d.nextAttemptAt } : {}),
  };
}

// One real backend `TimelineEvent` (order_timeline.py) per narrative `OrderEvent` kind -
// "status_checks" is the one variant the backend deliberately doesn't produce (BE-07: no
// periodic no-change poll history is recorded), so it never reaches this switch.
function toEvent(e: OperatorOrderTimelineEvent): OrderEvent {
  switch (e.kind) {
    case "received":
      return {
        id: e.id,
        kind: "received",
        at: e.at,
        from: e.from ?? "",
        channel: e.channel ?? "",
        lines: e.lines ?? 0,
        units: e.units ?? 0,
      };
    case "checked":
      return { id: e.id, kind: "checked", at: e.at, summary: e.summary ?? "" };
    case "sent":
      return {
        id: e.id,
        kind: "sent",
        at: e.at,
        erpName: e.erpName ?? "",
        erpOrderNumber: e.erpOrderNumber ?? "",
        where: e.where ?? "",
        setupUsed: e.setupUsed ?? "",
        request: e.request ?? "",
      };
    case "status_read":
      return {
        id: e.id,
        kind: "status_read",
        at: e.at,
        erpName: e.erpName ?? "",
        status: (e.status ?? "waiting") as OrderStatus,
        nativeValue: e.nativeValue ?? "",
      };
    case "update_sent":
      return {
        id: e.id,
        kind: "update_sent",
        at: e.at,
        status: (e.status ?? "waiting") as OrderStatus,
        deliveries: (e.deliveries ?? []).map(toDelivery),
      };
    case "refused":
      return { id: e.id, kind: "refused", at: e.at, erpName: e.erpName ?? "", reason: e.reason ?? "" };
    default:
      // "waiting", and a fallback for any future kind: both show a reason line.
      return { id: e.id, kind: "waiting", at: e.at, reason: e.reason ?? "" };
  }
}

function toDetail(o: OperatorOrderDetail, lookups: Lookups): OrderDetail {
  const erpInstance = o.owningErpInstanceId ? lookups.erpInstance.get(o.owningErpInstanceId) : undefined;
  const resellerName = lookups.resellerName.get(o.tenantId) ?? o.tenantId;
  const subsidiaryId = o.parties.subsidiaryId;
  return {
    id: o.orderId,
    number: o.clientReference || o.orderId,
    numberIsErpNative: o.clientReferenceIsErpNative,
    status: o.displayStatus as OrderStatus,
    reseller: { id: o.tenantId, name: resellerName, shortName: resellerName },
    subsidiary: { id: subsidiaryId, name: lookups.subsidiaryName.get(subsidiaryId) ?? subsidiaryId },
    receivedAt: o.timeline[0]?.occurredAt ?? FIXTURE_NOW,
    hasProblem: o.hasProblem,
    resellerName,
    connection: { id: o.owningErpInstanceId ?? "", name: o.connectionLabel ?? "—" },
    erpName: erpInstance?.erpType ?? "—",
    erpOrderNumber: o.erpOrderId,
    events: o.events.map(toEvent),
    lines: o.lines.map(toLine),
  };
}

function toFilterInput(f: OrderFilter): GqlOrderFilterInput {
  return {
    range: f.range,
    hasProblem: f.problem,
    q: f.q,
    status: f.status,
    subsidiaryId: f.subsidiary,
    page: f.page ?? 1,
  };
}

export const graphqlOrdersApi: OrdersApi = {
  orders: async (filter) => {
    const [{ orderPage }, lookups] = await Promise.all([
      request<{ orderPage: GqlOrderPage }>(ORDER_PAGE_QUERY, { filter: toFilterInput(filter) }),
      loadLookups(),
    ]);
    return {
      items: orderPage.items.map((o) => toSummary(o, lookups)),
      total: orderPage.total,
      page: orderPage.page,
      pageSize: orderPage.pageSize,
    };
  },

  order: async (id) => {
    const [{ order }, lookups] = await Promise.all([
      request<{ order: OperatorOrderDetail | null }>(OPERATOR_ORDER_QUERY, { orderId: id }),
      loadLookups(),
    ]);
    if (!order) throw new NotFoundError("Order");
    return toDetail(order, lookups);
  },

  subsidiaries: async () => {
    const { subsidiaries } = await request<{ subsidiaries: Subsidiary[] }>(SUBSIDIARIES_QUERY);
    return subsidiaries.map((s) => ({ id: s.subsidiaryId, name: s.name }));
  },

  resendUpdate: async (orderId) => {
    const [{ resendOrderUpdate }, lookups] = await Promise.all([
      request<{ resendOrderUpdate: { order: OperatorOrderDetail; delivered: number } }>(
        RESEND_ORDER_UPDATE_MUTATION,
        { orderId },
      ),
      loadLookups(),
    ]);
    return { order: toDetail(resendOrderUpdate.order, lookups), delivered: resendOrderUpdate.delivered };
  },

  // The backend's retryDelivery re-drives the ERP push as a whole; it has no per-endpoint
  // granularity (eventId/endpointId) to retry just one reseller delivery. ponytail: split
  // once a per-endpoint retry mutation exists server-side.
  retryDelivery: async ({ orderId }) => {
    await request<{ retryDelivery: boolean }>(RETRY_DELIVERY_MUTATION, { orderId });
    const [{ order }, lookups] = await Promise.all([
      request<{ order: OperatorOrderDetail | null }>(OPERATOR_ORDER_QUERY, { orderId }),
      loadLookups(),
    ]);
    if (!order) throw new NotFoundError("Order");
    return toDetail(order, lookups);
  },
};

export const ordersApi: OrdersApi = usesGraphql ? graphqlOrdersApi : fixtureOrdersApi;
