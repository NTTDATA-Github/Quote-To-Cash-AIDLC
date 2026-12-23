import { queryOptions } from "@tanstack/react-query";
import type { Id } from "@/data/types";
import { connectionsApi } from "./api";

/** Query keys, kept in one place so mutations invalidate exactly what they change. */
export const connectionKeys = {
  all: ["connections"] as const,
  list: ["connections", "list"] as const,
  detail: (id: Id) => ["connections", "detail", id] as const,
  wizardTypes: ["connections", "wizardTypes"] as const,
  draft: (id: Id) => ["connections", "draft", id] as const,
};

/** Query definitions. Screens read connection data only through these. */
export const connectionQueries = {
  list: () => queryOptions({ queryKey: connectionKeys.list, queryFn: connectionsApi.connections }),
  detail: (id: Id) =>
    queryOptions({ queryKey: connectionKeys.detail(id), queryFn: () => connectionsApi.connection(id) }),
  wizardTypes: () =>
    queryOptions({
      queryKey: connectionKeys.wizardTypes,
      queryFn: connectionsApi.wizardErpTypes,
      staleTime: Infinity,
    }),
  draft: (id: Id) =>
    queryOptions({ queryKey: connectionKeys.draft(id), queryFn: () => connectionsApi.connectionDraft(id) }),
};
