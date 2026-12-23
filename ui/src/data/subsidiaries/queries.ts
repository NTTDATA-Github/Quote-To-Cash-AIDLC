import { queryOptions } from "@tanstack/react-query";
import type { Id } from "@/data/types";
import { subsidiariesApi } from "./api";

/** Query keys, kept in one place so mutations invalidate exactly what they change. */
export const keys = {
  all: ["subsidiaries"] as const,
  list: ["subsidiaries", "list"] as const,
  detail: (id: Id) => ["subsidiaries", "detail", id] as const,
  resellers: (id: Id) => ["subsidiaries", "detail", id, "resellers"] as const,
  connections: ["subsidiaries", "connections"] as const,
};

/** Query definitions. Screens read subsidiaries only through these. */
export const queries = {
  subsidiaries: () => queryOptions({ queryKey: keys.list, queryFn: subsidiariesApi.subsidiaries }),
  subsidiary: (id: Id) =>
    queryOptions({ queryKey: keys.detail(id), queryFn: () => subsidiariesApi.subsidiary(id) }),
  subsidiaryResellers: (id: Id) =>
    queryOptions({ queryKey: keys.resellers(id), queryFn: () => subsidiariesApi.subsidiaryResellers(id) }),
  connections: () => queryOptions({ queryKey: keys.connections, queryFn: subsidiariesApi.connections }),
};
