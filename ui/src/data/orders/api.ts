/*
 * Orders: one method per future operator GraphQL operation. `fixtureOrdersApi` serves the
 * fictional samples from an in-memory store until the backend lands.
 */
import { NotFoundError, RejectedError, respond } from "../client";
import type { Id } from "../types";
import { buildOrderFixtures, endpointsFor, FIXTURE_NOW, subsidiaryList } from "./fixtures";
import type {
  Named,
  OrderDetail,
  OrderFilter,
  OrderPage,
  OrderRange,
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

export const ordersApi: OrdersApi = fixtureOrdersApi;
