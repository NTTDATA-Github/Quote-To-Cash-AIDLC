/*
 * What the operator GraphQL API will return for orders. Dates are ISO strings.
 * This is the operator console, so ERP order numbers appear here; reseller APIs never carry them.
 */
import type { Id } from "../types";

export type OrderStatus = "confirmed" | "waiting" | "rejected" | "closed" | "held";

export type OrderRange = "7d" | "30d" | "90d";

export interface Named {
  id: Id;
  name: string;
}

export interface OrderSummary {
  id: Id;
  /** The reseller's PO number, or our own order ID when the reseller sent none. */
  number: string;
  /** True when `number` is our own order ID or the ERP's own order number, not a real
   * PO the reseller sent — only possible for an order adopted straight from the ERP. */
  numberIsErpNative: boolean;
  status: OrderStatus;
  reseller: Named & { shortName: string };
  subsidiary: Named;
  receivedAt: string;
  /** Rejected, held or waiting, or an update that could not be delivered. */
  hasProblem: boolean;
}

export interface OrderFilter {
  range?: OrderRange;
  problem?: boolean;
  q?: string;
  status?: OrderStatus;
  subsidiary?: Id;
  /** 1-based. */
  page?: number;
}

export interface OrderPage {
  items: OrderSummary[];
  total: number;
  page: number;
  pageSize: number;
}

export interface Delivery {
  endpointId: Id;
  /** Shortened endpoint URL, safe to show. */
  endpoint: string;
  state: "delivered" | "failed";
  at: string;
  httpStatus?: number;
  attempts: number;
  nextAttemptAt?: string;
}

export interface StatusCheck {
  at: string;
  nativeValue: string;
}

interface EventBase {
  id: Id;
  at: string;
}

export type OrderEvent =
  | (EventBase & { kind: "received"; from: string; channel: string; lines: number; units: number })
  | (EventBase & { kind: "checked"; summary: string })
  | (EventBase & {
      kind: "sent";
      erpName: string;
      erpOrderNumber: string;
      where: string;
      setupUsed: string;
      /** The exact request, with secrets redacted. */
      request: string;
    })
  | (EventBase & { kind: "status_checks"; until: string; checks: StatusCheck[] })
  | (EventBase & { kind: "status_read"; erpName: string; status: OrderStatus; nativeValue: string })
  | (EventBase & { kind: "update_sent"; status: OrderStatus; deliveries: Delivery[] })
  | (EventBase & { kind: "refused"; erpName: string; reason: string })
  | (EventBase & { kind: "waiting"; reason: string });

export interface OrderLine {
  id: Id;
  product: string;
  resellerCode: string;
  erpItem: string;
  ordered: number;
  shipped: number;
  invoiced: number;
}

export interface OrderDetail extends OrderSummary {
  resellerName: string;
  connection: Named;
  /** "NetSuite", "SAP", "Odoo": the ERP product of the connection. */
  erpName: string;
  erpOrderNumber: string | null;
  events: OrderEvent[];
  lines: OrderLine[];
}

export interface ResendResult {
  order: OrderDetail;
  delivered: number;
}
