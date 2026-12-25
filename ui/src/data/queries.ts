import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import { api, type StatusRulesRef, type VersionRef } from "./api";
import type { Id, StatusRule } from "./types";

/** Query keys, kept in one place so mutations invalidate exactly what they change. */
export const keys = {
  consoleCounts: ["consoleCounts"] as const,
  erpTypes: ["erpTypes"] as const,
  erpType: (id: Id) => ["erpTypes", id] as const,
  erpTypeAssistantDraft: ["erpTypes", "assistantDraft"] as const,
  statusRules: (ref: StatusRulesRef) =>
    ["erpTypes", ref.typeId, "v", ref.version, "statusRules", ref.connectionId ?? null] as const,
  errorSettings: (ref: VersionRef) => ["erpTypes", ref.typeId, "v", ref.version, "errors"] as const,
};

/** Query definitions. Screens read data only through these. */
export const queries = {
  currentUser: () => queryOptions({ queryKey: ["currentUser"], queryFn: api.currentUser }),
  consoleCounts: () =>
    queryOptions({ queryKey: keys.consoleCounts, queryFn: api.consoleCounts, refetchInterval: 60_000 }),
  erpTypes: () => queryOptions({ queryKey: keys.erpTypes, queryFn: api.erpTypes }),
  erpType: (id: Id) => queryOptions({ queryKey: keys.erpType(id), queryFn: () => api.erpType(id) }),
  erpTypeAssistantDraft: () =>
    queryOptions({ queryKey: keys.erpTypeAssistantDraft, queryFn: api.erpTypeAssistantDraft }),
  statusRules: (ref: StatusRulesRef) =>
    queryOptions({
      queryKey: keys.statusRules(ref),
      queryFn: () => api.statusRules(ref),
      placeholderData: keepPreviousData,
    }),
  statusTrial: (rules: StatusRule[], values: Record<string, string>) =>
    queryOptions({
      queryKey: ["statusTrial", rules, values],
      queryFn: () => api.tryStatusRules({ rules, values }),
      placeholderData: keepPreviousData,
      staleTime: Infinity,
    }),
  errorSettings: (ref: VersionRef) =>
    queryOptions({ queryKey: keys.errorSettings(ref), queryFn: () => api.errorSettings(ref) }),
};
