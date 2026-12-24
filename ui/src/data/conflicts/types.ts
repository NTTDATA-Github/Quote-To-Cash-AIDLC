/* What the operator GraphQL API will return for conflicts. Dates are ISO strings. */
import type { Named } from "../orders/types";
import type { Id } from "../types";

/** Mirrors the backend's `ConflictCategory` (lowercased) — see `TYPE_LABEL` in `board.ts`. */
export type ConflictType =
  | "customer_on_hold"
  | "product_not_found"
  | "price_mismatch"
  | "address_problem"
  | "duplicate_order"
  | "erp_unreachable"
  | "other";

export type Severity = "high" | "medium" | "low";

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
  /** Every conflict id in the group — what a resolve/retry action sends, never `id`
   * above (BE-06: an action takes explicit ids, not a group id). */
  conflictIds: Id[];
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
  problem: "cant_sign_in" | "unreachable";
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
  /** The whole group being decided on — its own `conflictIds` is what's sent to the
   * server (BE-06: explicit ids, never a group id); the rest lets the api rebuild the
   * group's display state locally once the server has no open group left to re-fetch. */
  group: ConflictGroup;
  choiceId: Id;
  note?: string;
}
