/*
 * Request tester types, as the operator GraphQL API will return them. The server builds
 * each request from the ERP type, the connection and the order; secrets never leave it.
 */
import type { Id } from "../types";

export type ConnectionEnvironment = "production" | "test";

export interface TesterConnection {
  id: Id;
  /** How the picker names it, for example "SAP, test system". */
  label: string;
  environment: ConnectionEnvironment;
}

export interface SampleOrder {
  id: Id;
  /** For example "CDW-PO-10422 · 2 lines · SAP 1000123". */
  label: string;
}

export interface TesterOperationSummary {
  id: Id;
  method: "GET" | "POST";
  name: string;
  when: string;
  /** True when running it for real creates or changes data in the ERP. */
  writes: boolean;
}

export interface TesterSetup {
  typeId: Id;
  connections: TesterConnection[];
  orders: SampleOrder[];
  operations: TesterOperationSummary[];
}

/** Where a part of the request comes from. */
export type RequestOrigin = "connection" | "setup" | "order" | "secret";

export interface UrlSegment {
  text: string;
  origin: RequestOrigin;
  /** In plain words, for example "Web address of this connection". */
  from: string;
}

export interface RequestPart {
  name: string;
  /** Null for a secret, which is never sent to the browser. */
  value: string | null;
  comesFrom: string;
}

export interface PreparedRequest {
  operation: TesterOperationSummary;
  url: UrlSegment[];
  /** How we sign in, which happens on its own. */
  signIn: string;
  partsTitle: string;
  parts: RequestPart[];
  headers: RequestPart[];
  /** JSON body for writes, with secrets already left out. */
  body: string | null;
}

export interface RequestRef {
  typeId: Id;
  connectionId: Id;
  orderId: Id;
  operationId: Id;
}

export type RunMode = "preview" | "live";

export interface ResponseValue {
  key: string;
  value: string;
  /** What the portal uses it for; null when it is not used. */
  usedFor: string | null;
}

export interface RunResult {
  mode: RunMode;
  /** Null for a JSON-RPC connection (no HTTP status to show) or for a preview with no
   * saved answer on file. */
  httpStatus: number | null;
  /** For a live run. */
  durationMs: number | null;
  /** For a preview: when the saved answer was received; null when there is none. */
  savedAt: string | null;
  values: ResponseValue[];
  understood: { label: string; value: string }[];
  raw: string;
  /** Set instead of a thrown error so a failed live send still renders as a result, not a
   * crash. Null on success. */
  error: string | null;
}

export interface TestExample {
  id: Id;
  name: string;
}
