/*
 * Request tester operations. Each becomes one operator GraphQL operation when its backend
 * lands; until then `fixtureTesterApi` builds requests and answers from fictional samples.
 */
import { newId } from "@/lib/ids";
import { NotFoundError, RejectedError, respond } from "../client";
import type { Id } from "../types";
import { testerFixtures, type OperationTemplate, type TesterFixture } from "./fixtures";
import type {
  PreparedRequest,
  RequestPart,
  RequestRef,
  RunMode,
  RunResult,
  TestExample,
  TesterSetup,
} from "./types";

export interface TesterApi {
  testerSetup: (typeId: Id) => Promise<TesterSetup>;
  /** The exact request the engine would send, without secrets. */
  prepareRequest: (ref: RequestRef) => Promise<PreparedRequest>;
  /**
   * "preview" sends nothing and returns the last real answer. "live" sends it; writes are
   * refused on production connections.
   */
  runRequest: (input: RequestRef & { mode: RunMode }) => Promise<RunResult>;
  saveTestExample: (input: RequestRef & { mode: RunMode }) => Promise<TestExample>;
}

// ---------- Fixture implementation ----------

const LIVE_DURATION_MS = 412;

const savedExamples = new Map<Id, TestExample[]>();

/** Stored test examples per ERP type, for checks in tests. */
export function savedTestExamples(typeId: Id): TestExample[] {
  return savedExamples.get(typeId) ?? [];
}

function fixtureFor(typeId: Id): TesterFixture {
  const fx = testerFixtures[typeId];
  if (!fx) throw new NotFoundError("Request tester setup");
  return fx;
}

function resolve(text: string, vars: Record<string, string>): string {
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => vars[name] ?? whole);
}

function parts(list: RequestPart[], vars: Record<string, string>): RequestPart[] {
  return list.map((p) => ({ ...p, value: p.value === null ? null : resolve(p.value, vars) }));
}

function lookup(ref: RequestRef) {
  const fx = fixtureFor(ref.typeId);
  const connection = fx.connections.find((c) => c.id === ref.connectionId);
  if (!connection) throw new NotFoundError("Connection");
  const order = fx.orders.find((o) => o.id === ref.orderId);
  if (!order) throw new NotFoundError("Order");
  const operation = fx.operations.find((o) => o.id === ref.operationId);
  if (!operation) throw new NotFoundError("Request");
  return { fx, connection, operation, vars: { ...connection.vars, ...order.vars } };
}

function summary(op: OperationTemplate) {
  return { id: op.id, method: op.method, name: op.name, when: op.when, writes: op.writes };
}

function prepare(ref: RequestRef): PreparedRequest {
  const { operation, vars } = lookup(ref);
  const resolvedParts = parts(operation.parts, vars);
  return {
    operation: summary(operation),
    url: operation.url.map((s) => ({ ...s, text: resolve(s.text, vars) })),
    signIn: operation.signIn,
    partsTitle: operation.partsTitle,
    parts: resolvedParts,
    headers: parts(operation.headers, vars),
    body: operation.writes
      ? JSON.stringify(Object.fromEntries(resolvedParts.map((p) => [p.name, p.value ?? ""])), null, 2)
      : null,
  };
}

function run({ mode, ...ref }: RequestRef & { mode: RunMode }): RunResult {
  const { fx, connection, operation, vars } = lookup(ref);
  if (mode === "live" && operation.writes && connection.environment !== "test") {
    throw new RejectedError(
      "Sending orders for real only works on a test system, so no real order is ever created by accident.",
    );
  }
  const values = operation.response.map((r) => ({ ...r, value: resolve(r.value, vars) }));
  return {
    mode,
    httpStatus: 200,
    durationMs: mode === "live" ? LIVE_DURATION_MS : null,
    savedAt: mode === "preview" ? fx.savedAt : null,
    values,
    understood: operation.understood.map((u) => ({
      label: resolve(u.label, vars),
      value: resolve(u.value, vars),
    })),
    raw: JSON.stringify(Object.fromEntries(values.map((v) => [v.key, v.value])), null, 2),
  };
}

export const fixtureTesterApi: TesterApi = {
  testerSetup: async (typeId) => {
    const fx = fixtureFor(typeId);
    return respond<TesterSetup>({
      typeId,
      connections: fx.connections.map(({ id, label, environment }) => ({ id, label, environment })),
      orders: fx.orders.map(({ id, label }) => ({ id, label })),
      operations: fx.operations.map(summary),
    });
  },
  prepareRequest: async (ref) => respond(prepare(ref)),
  runRequest: async (input) => respond(run(input)),
  saveTestExample: async (input) => {
    const { fx, operation } = lookup(input);
    const order = fx.orders.find((o) => o.id === input.orderId);
    run(input);
    const example: TestExample = {
      id: newId("test-example"),
      name: `${operation.name}, ${order?.vars.po ?? input.orderId}`,
    };
    savedExamples.set(input.typeId, [...savedTestExamples(input.typeId), example]);
    return respond(example);
  },
};

export const testerApi: TesterApi = fixtureTesterApi;
