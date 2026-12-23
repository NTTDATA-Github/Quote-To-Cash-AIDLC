import { queryOptions } from "@tanstack/react-query";
import type { Id } from "@/data/types";
import { resellersApi } from "./api";

/** Query keys, kept in one place so mutations invalidate exactly what they change. */
export const keys = {
  all: ["resellers"] as const,
  list: ["resellers", "list"] as const,
  detail: (id: Id) => ["resellers", "detail", id] as const,
};

/** Query definitions. Screens read resellers only through these. */
export const queries = {
  resellers: () => queryOptions({ queryKey: keys.list, queryFn: resellersApi.resellers }),
  reseller: (id: Id) => queryOptions({ queryKey: keys.detail(id), queryFn: () => resellersApi.reseller(id) }),
};
