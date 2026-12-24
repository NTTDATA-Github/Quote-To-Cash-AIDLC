/*
 * ERP connections: what the operator GraphQL API will return for connections and for the
 * Connect wizard's draft. Dates are ISO 8601 strings; screens format them.
 * A secret is never returned, only when it was saved, by whom and its last 4 characters.
 */
import type { ConnectionHealth, Id } from "@/data/types";

export type Environment = "production" | "sandbox";

export interface ConnectionSummary {
  id: Id;
  name: string;
  typeId: Id;
  typeName: string;
  environment: Environment;
  live: boolean;
  health: ConnectionHealth;
  subsidiaryCount: number;
}

// ---------- Checks ----------

export type CheckKind = "sign_in" | "reachable" | "sending" | "reading";
export type CheckOutcome = "passed" | "failed" | "not_run";

export interface ConnectionCheck {
  kind: CheckKind;
  outcome: CheckOutcome;
  /** When it last happened: token fetched, last order sent, last update read. */
  at: string | null;
  /** How long the ERP took to answer, for the reachability check. */
  answerMs?: number;
  /** Shown instead of the usual detail, for example why it failed. */
  note?: string;
}

// ---------- The connection's own changes ----------

// BE-08: error rules/retry policy are type-level only, never a connection's own change —
// `ErrorRule`/`ErrorSettings` (data/types.ts) carry no connection/scope concept at all,
// unlike `StatusRule`'s `scope`, so there is nothing for a connection to "own" here.
export type ChangeKind = "field_mapping" | "status_rule";

export interface OwnChange {
  id: Id;
  kind: ChangeKind;
  /** What the change does, in plain words. */
  description: string;
  state: "live" | "waiting_for_approval";
  addedAt: string;
  addedBy: string;
}

export interface ProposalCheck {
  label: string;
  passed: boolean;
}

/** One earlier turn of this box's own conversation, kept only to give the next message
 * context (e.g. a clarifying question's answer) — never rendered as a chat transcript,
 * unlike the Field Mapping chat panel (BE-13); this box keeps its own inline-review shape
 * (FE-14). */
export interface ChatTurn {
  role: "user" | "assistant";
  text: string;
}

/** What the assistant sent back for one message: a proposal to review, or (when it
 * couldn't confidently produce one) a clarifying question — never both. */
export interface ConnectionChatReply {
  proposal: ConnectionChangeProposal | null;
  clarification: string | null;
}

/** The assistant's real, structured proposal for one connection's own field override
 * (BE-02) — never applied until `addProposedChange` is called on it. `fieldKey` is what
 * `applyConnectionFieldOverride` needs to accept it; `baseToken` is the override's state
 * at propose time, carried straight through so a stale accept is rejected rather than
 * silently overwriting a change made in between. */
export interface ConnectionChangeProposal {
  connectionId: Id;
  connectionName: string;
  typeShortName: string;
  fieldKey: string;
  target: string;
  oldTransform: string;
  oldRule: Record<string, unknown>;
  newTransform: string;
  newRule: Record<string, unknown>;
  why: string;
  /** 0-100. */
  confidence: number;
  baseToken: string | null;
  /** True when the current override is already live for this connection — see
   * `applyConnectionFieldOverride`'s own BE-17 caveat. */
  overridesLiveChange: boolean;
  checks: ProposalCheck[];
}

// ---------- Subsidiaries ----------

/** Where a subsidiary's orders land in the ERP. */
export type ErpCompany =
  | { kind: "sap_sales_area"; salesOrg: string; channel: string; division: string }
  | { kind: "netsuite_subsidiary"; subsidiaryId: string }
  | { kind: "odoo_company"; companyId: string };

export interface ConnectionSubsidiary {
  id: Id;
  name: string;
  erpCompany: ErpCompany;
}

// ---------- Sign-in and limits ----------

// BE-12: `oauth_client_credentials` was dropped — the real `AuthType` enum deliberately
// excludes it (a token-exchange handshake is "a separate, later strategy"), and no
// connection in scope today needs it.
export type SignInMethod = "password";

export interface SecretInfo {
  savedAt: string;
  savedBy: string;
  /** True when the signed-in operator saved it. */
  savedByYou: boolean;
  last4: string;
  expiresOn: string | null;
}

export interface SignIn {
  method: SignInMethod;
  loginUrl: string | null;
  /** App ID or user name. */
  appId: string;
  secret: SecretInfo | null;
}

export interface RequestLimit {
  maxConcurrent: number;
  inUse: number;
}

export interface StatusPolling {
  openOrders: number;
  batchSize: number;
  everyMinutes: number;
  olderThanDays: number;
  olderEveryHours: number;
}

export interface ConnectionDetail {
  id: Id;
  name: string;
  typeId: Id;
  typeName: string;
  /** How operators refer to the ERP in sentences, for example "SAP". */
  typeShortName: string;
  /** The ERP type version this connection runs. */
  typeVersion: number;
  environment: Environment;
  live: boolean;
  paused: boolean;
  health: ConnectionHealth;
  /** When it went live; null if it hasn't. */
  since: string | null;
  address: string;
  /** SAP only: the SAP client number. */
  sapClient: string | null;
  timeoutSeconds: number;
  signIn: SignIn;
  checks: ConnectionCheck[];
  checksRunAt: string;
  ownChanges: OwnChange[];
  subsidiaries: ConnectionSubsidiary[];
  requestLimit: RequestLimit;
  polling: StatusPolling;
}

// ---------- Connect wizard ----------

export interface MappingPreviewRow {
  erpField: string;
  filledWith: string;
  source: "standard" | "changed";
}

/** An ERP type the wizard can connect to. */
export interface WizardErpType {
  id: Id;
  name: string;
  shortName: string;
  standardFieldCount: number;
  /** A few fields of a customised mapping, shown as an example. */
  mappingPreview: MappingPreviewRow[];
  /** A connection of the same type whose product codes can be copied. */
  copySource: { connectionId: Id; label: string } | null;
}

export interface DraftProduct {
  productId: Id;
  /** Portal product name, for example 'Laptop 14" (TG11)'. */
  name: string;
  /** Portal product code, for example "TG11". */
  code: string;
  unit: string;
  erpCode: string | null;
}

export interface DraftSignIn {
  method: SignInMethod;
  loginUrl: string;
  appId: string;
  /** Set once sign-in was tested and the secret saved. */
  secret: SecretInfo | null;
  secretExpiresOn: string | null;
}

/** A connection being set up. Saved after every step, so setup can resume. */
export interface ConnectionDraft {
  id: Id;
  typeId: Id;
  /** The furthest step the operator may open. */
  reachedStep: number;
  name: string;
  address: string;
  environment: Environment | null;
  signIn: DraftSignIn;
  subsidiaries: ConnectionSubsidiary[];
  mapping: "standard" | "custom";
  products: DraftProduct[];
}

export interface DraftPatch {
  typeId?: Id;
  name?: string;
  address?: string;
  environment?: Environment;
  signIn?: Pick<DraftSignIn, "method" | "loginUrl" | "appId" | "secretExpiresOn">;
  subsidiaries?: ConnectionSubsidiary[];
  mapping?: "standard" | "custom";
  products?: { productId: Id; erpCode: string | null }[];
}

export interface SignInInvite {
  email: string;
  expiresAt: string;
}

export interface ProductMatchResult {
  draft: ConnectionDraft;
  /** Products that got a code. */
  matched: { productId: Id; erpCode: string }[];
  /** Rows of the file that matched no portal product. */
  skippedRows: number;
}

export type DryRunOutcome = "passed" | "warning" | "failed";

export interface DryRunCheck {
  label: string;
  outcome: DryRunOutcome;
  /** The wizard step that fixes it. */
  fixStep?: number;
}

export interface DryRunResult {
  checks: DryRunCheck[];
  /** What the ERP will receive, in plain words. */
  receives: { label: string; value: string; fromStep?: number }[];
  /** The technical request, for those who want to see it. */
  request: string;
}
