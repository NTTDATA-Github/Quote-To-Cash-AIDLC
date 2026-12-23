import type { OrderFilter, OrderRange, OrderStatus } from "@/data/orders/types";
import { oneOf } from "@/lib/ids";

/** URL state of the Orders screen: filters and page. Shared by the list and the detail route. */
export interface OrdersSearch {
  range?: OrderRange;
  problem?: boolean;
  q?: string;
  status?: OrderStatus;
  subsidiary?: string;
  page?: number;
}

export const ORDER_RANGES: readonly OrderRange[] = ["7d", "30d", "90d"];
export const ORDER_STATUSES: readonly OrderStatus[] = ["confirmed", "waiting", "rejected", "closed", "held"];

const MAX_QUERY = 100;
const ID_PATTERN = /^[a-z0-9_-]{1,64}$/;

function text(value: unknown): string | undefined {
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return undefined;
}

export function validateOrdersSearch(search: Record<string, unknown>): OrdersSearch {
  const out: OrdersSearch = {};
  const range = oneOf(ORDER_RANGES, text(search.range) ?? "");
  if (range) out.range = range;
  if (search.problem === true || search.problem === "true") out.problem = true;
  const q = text(search.q)?.trim().slice(0, MAX_QUERY);
  if (q) out.q = q;
  const status = oneOf(ORDER_STATUSES, text(search.status) ?? "");
  if (status) out.status = status;
  const subsidiary = text(search.subsidiary);
  if (subsidiary && ID_PATTERN.test(subsidiary)) out.subsidiary = subsidiary;
  const page = Number(search.page);
  if (Number.isInteger(page) && page > 1) out.page = page;
  return out;
}

/** The API filter for a URL state. */
export function toOrderFilter(search: OrdersSearch): OrderFilter {
  return { ...search, page: search.page ?? 1 };
}
