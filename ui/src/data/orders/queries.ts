import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import type { Id } from "../types";
import { ordersApi } from "./api";
import type { OrderFilter } from "./types";

/** Query keys for orders, so mutations update exactly what they change. */
export const orderKeys = {
  all: ["orders"] as const,
  list: (filter: OrderFilter) => ["orders", "list", filter] as const,
  detail: (id: Id) => ["orders", "detail", id] as const,
  subsidiaries: ["orders", "subsidiaries"] as const,
};

export const orderQueries = {
  list: (filter: OrderFilter) =>
    queryOptions({
      queryKey: orderKeys.list(filter),
      queryFn: () => ordersApi.orders(filter),
      placeholderData: keepPreviousData,
    }),
  detail: (id: Id) => queryOptions({ queryKey: orderKeys.detail(id), queryFn: () => ordersApi.order(id) }),
  subsidiaries: () =>
    queryOptions({ queryKey: orderKeys.subsidiaries, queryFn: ordersApi.subsidiaries, staleTime: Infinity }),
};
