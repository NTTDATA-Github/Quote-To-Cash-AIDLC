/* What the operator GraphQL API will return for conflicts. Dates are ISO strings. */
import type { Named } from "../orders/types";
import type { Id } from "../types";

export type ConflictType = "rejected" | "price" | "not_delivered";

export type Severity = "high" | "medium";

/** "in_review" is decided but not finished, for example waiting for an approval. */
export type ConflictState = "open" | "in_review" | "resolved";

/** What choosing an option does to the group: closes it, keeps it in review, or asks an Admin first. */
export type ChoiceKind = "resolve" | "wait" | "approval";

export interface ConflictChoice {
  id: Id;
  label: string;
  /** What happens, in plain words. */
  effect: string;
  /** The label of the button that carries it out, e.g. "Retry 128 orders". */
  action: string;
  kind: ChoiceKind;
}

export interface ConflictOrderRef {
  orderId: Id;
  number: string;
  resellerName: string;
}

export interface ResellerQuote {
  id: Id;
  text: string;
  resellerId: Id;
}

export interface ConflictOutcome {
  choiceId: Id;
  summary: string;
  by: string;
  at: string;
  note: string | null;
  waitingForApproval: boolean;
}

export interface ConflictGroup {
  id: Id;
  title: string;
  type: ConflictType;
  subsidiary: Named;
  connection: Named;
  orderCount: number;
  severity: Severity;
  dueAt: string;
  /** Display name of the owner, or null when unassigned. */
  owner: string | null;
  explanation: string;
  /** The ERP's own message, unchanged. */
  erpSaid: string;
  quote: ResellerQuote | null;
  /** A suggestion from the assistant; the operator checks it before acting. */
  aiHint: string | null;
  /** The first orders of the group; `orderCount` has the full number. */
  orders: ConflictOrderRef[];
  choices: ConflictChoice[];
  state: ConflictState;
  outcome: ConflictOutcome | null;
}

/** A connection-wide problem: its orders wait for one fix and are not listed as conflicts. */
export interface ConnectionIncident {
  connection: Named;
  problem: "cant_sign_in";
  waitingOrders: number;
}

export interface ConflictBoard {
  /** Server time the board was read at; due times are relative to it. */
  asOf: string;
  /** The signed-in operator's display name, as used in `owner`. */
  me: string;
  groups: ConflictGroup[];
  incidents: ConnectionIncident[];
}

export interface ResolveInput {
  groupId: Id;
  choiceId: Id;
  note?: string;
}
