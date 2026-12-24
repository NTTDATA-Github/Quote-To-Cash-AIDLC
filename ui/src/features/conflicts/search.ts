import type { ConflictType } from "@/data/conflicts/types";
import { oneOf } from "@/lib/ids";

export type OwnerFilter = "anyone" | "me" | "unassigned";
export type StateFilter = "open" | "resolved";
export type ConflictView = "grouped" | "every";

/** URL state of the Conflicts screen: filters, view and the selected group. Defaults are left out. */
export interface ConflictsSearch {
  group?: string;
  q?: string;
  type?: ConflictType;
  subsidiary?: string;
  /** Default "anyone". */
  owner?: Exclude<OwnerFilter, "anyone">;
  /** Default "open", which means open and in review. */
  state?: Exclude<StateFilter, "open">;
  /** Default "grouped". */
  view?: Exclude<ConflictView, "grouped">;
}

export const CONFLICT_TYPES: readonly ConflictType[] = [
  "customer_on_hold",
  "product_not_found",
  "price_mismatch",
  "address_problem",
  "duplicate_order",
  "erp_unreachable",
  "other",
];
export const OWNER_FILTERS: readonly OwnerFilter[] = ["anyone", "me", "unassigned"];
export const STATE_FILTERS: readonly StateFilter[] = ["open", "resolved"];
export const CONFLICT_VIEWS: readonly ConflictView[] = ["grouped", "every"];

const ID_PATTERN = /^[a-z0-9_-]{1,64}$/;
const MAX_QUERY = 100;

function str(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function validateConflictsSearch(search: Record<string, unknown>): ConflictsSearch {
  const out: ConflictsSearch = {};
  const group = str(search.group);
  if (ID_PATTERN.test(group)) out.group = group;
  const q = str(search.q).trim().slice(0, MAX_QUERY);
  if (q) out.q = q;
  const type = oneOf(CONFLICT_TYPES, str(search.type));
  if (type) out.type = type;
  const subsidiary = str(search.subsidiary);
  if (ID_PATTERN.test(subsidiary)) out.subsidiary = subsidiary;
  const owner = oneOf(["me", "unassigned"] as const, str(search.owner));
  if (owner) out.owner = owner;
  if (str(search.state) === "resolved") out.state = "resolved";
  if (str(search.view) === "every") out.view = "every";
  return out;
}
