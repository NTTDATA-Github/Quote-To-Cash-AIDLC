import { queryOptions } from "@tanstack/react-query";
import { typeDocumentApi, type VersionRef } from "./api";

export const typeDocumentKeys = {
  document: (ref: VersionRef) => ["erpTypes", ref.typeId, "v", ref.version, "document"] as const,
  compare: (ref: VersionRef, withVersion: number) =>
    ["erpTypes", ref.typeId, "v", ref.version, "document", "compare", withVersion] as const,
};

export const typeDocumentQueries = {
  document: (ref: VersionRef) =>
    queryOptions({
      queryKey: typeDocumentKeys.document(ref),
      queryFn: () => typeDocumentApi.typeDocument(ref),
    }),
  compare: (ref: VersionRef, withVersion: number) =>
    queryOptions({
      queryKey: typeDocumentKeys.compare(ref, withVersion),
      queryFn: () => typeDocumentApi.compareTypeDocument({ ...ref, withVersion }),
    }),
};
