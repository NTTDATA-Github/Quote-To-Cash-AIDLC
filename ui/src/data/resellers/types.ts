/*
 * What the operator GraphQL API will return for resellers. Dates and times are ISO 8601
 * strings; screens format them. Secrets are never returned after registration, only
 * their last characters.
 */
import type { Id } from "@/data/types";

export const UPDATE_TYPES = ["confirmed", "shipped", "invoiced", "cancelled", "needs_correction"] as const;
export type UpdateType = (typeof UPDATE_TYPES)[number];

export const MAX_ENDPOINTS = 5;

export type ResellerProblem =
  | { kind: "endpoint_failing"; count: number }
  /** A subsidiary they buy from has no ERP customer ID, so their orders there are held. */
  | { kind: "setup_missing" };

export type ResellerStatus = "active" | "paused";

export interface ResellerSummary {
  id: Id;
  name: string;
  status: ResellerStatus;
  subsidiaryCount: number;
  problems: ResellerProblem[];
}

export interface BuysFrom {
  subsidiaryId: Id;
  subsidiaryName: string;
  connectionId: Id;
  connectionName: string;
  /** Null when not set: orders to this subsidiary are held. */
  erpCustomerId: string | null;
}

export type EndpointState =
  /** deliveredPercent7Days/lastUpdateAt are null when the real backend has no delivery
   * history to compute them from (it only exposes current failing/queued state). */
  | { kind: "delivering"; deliveredPercent7Days: number | null; lastUpdateAt: string | null }
  | {
      kind: "failing";
      since: string | null;
      /** The HTTP status the endpoint answers with, when known. */
      answer: number | null;
      queued: number;
      /** Retry timing isn't knowable: the real backend has no fixed backoff schedule. */
      retryEveryMinutes: number | null;
      nextRetryAt: string | null;
    }
  | { kind: "paused"; queued: number };

export interface Endpoint {
  id: Id;
  url: string;
  state: EndpointState;
}

export interface TestResult {
  ok: boolean;
  /** The HTTP status the endpoint answered with, or null if it couldn't be reached. */
  answer: number | null;
  millis: number;
}

export type QuoteStatus = "issued" | "accepted" | "expired";

export interface Quote {
  id: string;
  subsidiaryId: Id;
  subsidiaryName: string;
  product: string;
  unitPrice: number;
  currency: string;
  /** ISO date (yyyy-mm-dd). */
  validUntil: string;
  status: QuoteStatus;
}

export interface OrderChannels {
  /** The Order API client and the last characters of its key, or null when not used. */
  api: { clientId: string; keyEnding: string } | null;
  /** The purchase order file format, or null when files are not used. */
  files: string | null;
  autoCreate: { on: boolean; afterCleanOrders: number };
}

export interface ResellerDetail extends ResellerSummary {
  contactEmail: string | null;
  buysFrom: BuysFrom[];
  endpoints: Endpoint[];
  /** Null when there's more than one endpoint: the real backend keeps one secret per
   * endpoint, not one per reseller, so there's no single ending to show here. */
  signingSecretEnding: string | null;
  quotes: Quote[];
  updateTypes: UpdateType[];
  channels: OrderChannels;
}

export interface QuoteInput {
  resellerId: Id;
  subsidiaryId: Id;
  product: string;
  unitPrice: number;
  currency: string;
  validUntil: string;
}

export interface RegisterResellerInput {
  id: Id;
  name: string;
  contactEmail: string;
  buysFrom: { subsidiaryId: Id; erpCustomerId: string | null }[];
  endpoints: string[];
  updateTypes: UpdateType[];
  orderApi: boolean;
  orderFiles: boolean;
}

/** Shown once, right after registration. The server keeps only hashes. One signing
 * secret per endpoint (the real backend issues one each, not one per reseller). */
export interface RegisteredReseller {
  reseller: ResellerDetail;
  apiKey: string | null;
  signingSecrets: { url: string; secret: string }[];
}
