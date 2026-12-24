/*
 * Request tester operations — BE-18: wired to the real engine (never `poc/`), not gated
 * behind `usesGraphql` (same reasoning as `data/connections/api.ts`'s dry run): there is
 * no meaningful fixture for what a real `Profile` actually builds. `saveTestExample` has
 * no backend persistence yet and stays unavailable rather than faking a save against ids
 * the old fixture data never had.
 */
import { graphqlRequest } from "@/api/client";
import {
  PREPARE_TESTER_REQUEST_QUERY,
  type PreparedRequestReply,
  RUN_TESTER_REQUEST_MUTATION,
  type RunResultReply,
  TESTER_SETUP_QUERY,
  type TesterOperationReply,
  type TesterSetupReply,
} from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError } from "../client";
import type { Id } from "../types";
import type {
  ConnectionEnvironment,
  PreparedRequest,
  RequestOrigin,
  RequestRef,
  RunMode,
  RunResult,
  TestExample,
  TesterOperationSummary,
  TesterSetup,
} from "./types";

function gqlRequest<TData>(query: string, variables: Record<string, unknown>): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

function toOperationSummary(op: TesterOperationReply): TesterOperationSummary {
  return { ...op, method: op.method as TesterOperationSummary["method"] };
}

export interface TesterApi {
  testerSetup: (typeId: Id) => Promise<TesterSetup>;
  /** The exact request the engine would send, without secrets. */
  prepareRequest: (ref: RequestRef) => Promise<PreparedRequest>;
  /**
   * "preview" sends nothing — there is no saved answer to show instead. "live" sends it;
   * submitting or cancelling for real is refused on anything but a sandbox connection.
   */
  runRequest: (input: RequestRef & { mode: RunMode }) => Promise<RunResult>;
  saveTestExample: (input: RequestRef & { mode: RunMode }) => Promise<TestExample>;
}

export const testerApi: TesterApi = {
  testerSetup: async (typeId) => {
    const data = await gqlRequest<{ testerSetup: TesterSetupReply }>(TESTER_SETUP_QUERY, {
      erpType: typeId,
    });
    const setup = data.testerSetup;
    return {
      typeId,
      connections: setup.connections.map((c) => ({
        id: c.id,
        label: c.label,
        environment: c.environment as ConnectionEnvironment,
      })),
      orders: setup.orders,
      operations: setup.operations.map(toOperationSummary),
    };
  },
  prepareRequest: async (ref) => {
    const data = await gqlRequest<{ prepareTesterRequest: PreparedRequestReply | null }>(
      PREPARE_TESTER_REQUEST_QUERY,
      { connectionId: ref.connectionId, orderId: ref.orderId, operationId: ref.operationId },
    );
    const prepared = data.prepareTesterRequest;
    if (!prepared) throw new NotFoundError("Request");
    return {
      ...prepared,
      operation: toOperationSummary(prepared.operation),
      url: prepared.url.map((s) => ({ text: s.text, origin: s.origin as RequestOrigin, from: s.from })),
    };
  },
  runRequest: async (input) => {
    const data = await gqlRequest<{ runTesterRequest: RunResultReply }>(RUN_TESTER_REQUEST_MUTATION, {
      connectionId: input.connectionId,
      orderId: input.orderId,
      operationId: input.operationId,
      mode: input.mode,
    });
    return { ...data.runTesterRequest, mode: data.runTesterRequest.mode as RunMode };
  },
  saveTestExample: () => {
    throw new RejectedError("Saving test examples isn't available yet.");
  },
};
