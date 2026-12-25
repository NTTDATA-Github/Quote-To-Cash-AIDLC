/*
 * Domain types the screens use. They mirror the planned operator GraphQL schema, so a
 * screen doesn't change when its data moves from fixtures to the API.
 * Dates are ISO 8601 strings; screens format them.
 */

export type Id = string;

// ---------- ERP types ----------

export type VersionState = "draft" | "in_review" | "live" | "retired";

export interface TestResult {
  passed: number;
  total: number;
}

export interface ErpTypeVersion {
  version: number;
  state: VersionState;
  /** What changed in this version, in plain words. */
  summary: string;
  liveSince?: string;
  approvedBy?: string;
  tests?: TestResult;
}

/** Something waiting on an ERP type: a draft for approval, or an assistant draft to check. */
export type ErpTypeWaiting =
  { kind: "draft"; version: number } | { kind: "assistant_draft"; toCheck: number };

export interface ErpTypeSummary {
  id: Id;
  name: string;
  live: { version: number; since: string } | null;
  waiting: ErpTypeWaiting | null;
  connectionCount: number;
}

// ---------- Connections ----------

export type ConnectionHealth = "working" | "cant_sign_in" | "unreachable" | "not_live" | "paused";

export interface ConnectionUse {
  id: Id;
  name: string;
  typeVersion: number;
  ownChanges: number;
  health: ConnectionHealth;
}

export interface ErpTypeDetail {
  id: Id;
  name: string;
  /** How operators refer to the ERP in sentences, for example "SAP". */
  shortName: string;
  versions: ErpTypeVersion[];
  connections: ConnectionUse[];
}

// ---------- ERP type assistant draft ----------
// What the "add ERP type with the assistant" screen (FE-08) shows while a type has never
// gone live: the assistant's read of the shared documents, laid out as one item per thing
// it worked out, some needing an explicit check before the draft can be approved.

export interface AssistantDraftItem {
  id: Id;
  title: string;
  summary: string;
  /** Needs an explicit "Looks right"/"Change it" before the draft can be approved. */
  needsCheck: boolean;
  /** Why the assistant isn't sure; set only when `needsCheck` is true. */
  question?: string;
  /** Where in the shared documents this came from, for "See where this came from". */
  source: string;
}

export type AssistantDraftDocumentKind = "pdf" | "json";

export interface AssistantDraftDocument {
  id: Id;
  label: string;
  kind: AssistantDraftDocumentKind;
}

export interface AssistantDraft {
  typeId: Id;
  typeName: string;
  items: AssistantDraftItem[];
  /** What the assistant read to produce this draft. */
  documents: AssistantDraftDocument[];
  /** What each real connection of this type will need, to sign in and route orders. */
  credentialFields: string[];
}

// ---------- Shell ----------

export interface ConsoleCounts {
  /** Open conflict groups plus connection incidents. */
  openConflicts: number;
}

export interface CurrentUser {
  name: string;
  initials: string;
  roles: ("ADMIN" | "INTEGRATION" | "ORDER_OPS")[];
}

// ---------- Status rules ----------

/** The canonical order statuses a rule can produce, plus "leave it as it is". */
export type RuleOutcome = "CONFIRMED" | "CLOSED" | "CANCELLED" | "NO_CHANGE";

export type ConditionOp = "any_of" | "none_of" | "empty" | "not_empty" | "contains" | "gt" | "lt";

export interface Condition {
  kind: "condition";
  id: Id;
  /** Key of a status field read from the ERP, see `StatusField`. */
  field: string;
  op: ConditionOp;
  values: string[];
}

export interface ConditionGroup {
  kind: "group";
  id: Id;
  match: "all" | "any";
  items: (Condition | ConditionGroup)[];
}

export type RuleScope = { kind: "type" } | { kind: "connection"; connectionId: Id; connectionName: string };

export interface StatusRule {
  id: Id;
  name: string;
  scope: RuleScope;
  when: ConditionGroup;
  then: RuleOutcome;
  /** Why this rule gives this outcome, in plain words. */
  why: string;
}

/** A value the ERP returns that rules can test, for example SAP's OverallSDProcessStatus. */
export interface StatusField {
  key: string;
  erpField: string;
  label: string;
}

export interface ConnectionRef {
  id: Id;
  name: string;
}

export interface StatusRuleSet {
  typeId: Id;
  version: number;
  /** Set when the rules shown include one connection's own rules. */
  connection: ConnectionRef | null;
  /** Connections that add their own status rules, for the "Rules for" picker. */
  connectionsWithOwnRules: ConnectionRef[];
  /** Example values for "Try values", taken from a recent real answer. */
  sample: Record<string, string>;
  fields: StatusField[];
  /** In evaluation order: the connection's own rules first, then the type's. */
  rules: StatusRule[];
}

export type RuleTraceOutcome = "matched" | "no_match" | "not_checked";

export interface StatusTrial {
  outcome: RuleOutcome;
  matchedRuleId: Id | null;
  trace: { ruleId: Id; outcome: RuleTraceOutcome }[];
}

// ---------- Errors and retries ----------

export type ErrorAction =
  "refresh_token_retry_once" | "stop_alert" | "needs_decision" | "retry_backoff" | "verify_then_decide";

/** What a rule matches. An empty `statuses` list with `otherwise` matches any other error of those codes. */
export interface ErrorMatch {
  statuses: (number | "TIMEOUT")[];
  messageContains?: string;
  header?: { name: string; value: string };
  /** The request was sent and no answer came back. */
  afterSending?: boolean;
  /** Matches anything else with these statuses that earlier rules didn't catch. */
  otherwise?: boolean;
}

export interface ErrorRule {
  id: Id;
  match: ErrorMatch;
  action: ErrorAction;
  /** Text resellers see. Null means they are told nothing. */
  resellerMessage: string | null;
  /** Shown instead of a message when resellers are told nothing, for example "the order waits". */
  silentNote?: string;
  /** Built-in rules come from the API style and can't be edited. */
  builtIn: boolean;
}

export interface RetryPolicy {
  scheduleMinutes: number[];
  thenEveryMinutes: number;
  giveUpAfterHours: number;
  /** JSONPath of the error message in the ERP's answer. */
  messagePath: string;
}

export interface ErrorSettings {
  typeId: Id;
  version: number;
  rules: ErrorRule[];
  retry: RetryPolicy;
}

export type ErrorRuleInput = Omit<ErrorRule, "id" | "builtIn">;
