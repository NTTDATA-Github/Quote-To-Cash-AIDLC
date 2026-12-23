import { queryOptions } from "@tanstack/react-query";
import { mappingApi, type VersionRef } from "./api";

export const mappingKeys = {
  mapping: (ref: VersionRef) => ["erpTypes", ref.typeId, "v", ref.version, "mapping"] as const,
};

export const mappingQueries = {
  mapping: (ref: VersionRef) =>
    queryOptions({ queryKey: mappingKeys.mapping(ref), queryFn: () => mappingApi.mapping(ref) }),
};
