import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import type { Id } from "../types";
import { testerApi } from "./api";
import type { RequestRef } from "./types";

export const testerKeys = {
  setup: (typeId: Id) => ["erpTypes", typeId, "tester"] as const,
  request: (ref: RequestRef) =>
    ["erpTypes", ref.typeId, "tester", ref.connectionId, ref.orderId, ref.operationId] as const,
};

export const testerQueries = {
  setup: (typeId: Id) =>
    queryOptions({ queryKey: testerKeys.setup(typeId), queryFn: () => testerApi.testerSetup(typeId) }),
  request: (ref: RequestRef) =>
    queryOptions({
      queryKey: testerKeys.request(ref),
      queryFn: () => testerApi.prepareRequest(ref),
      placeholderData: keepPreviousData,
    }),
};
