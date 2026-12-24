import type { Tone } from "@/components";
import type { ConflictGroup, ConflictOrderRef, ConflictType, Severity } from "@/data/conflicts/types";
import { plural } from "@/lib/format";
import type { ConflictsSearch } from "./search";

// Same wording as the backend's own `LABELS` (categories.py), so the filter dropdown
// and each card's title never disagree about what a category is called.
export const TYPE_LABEL: Record<ConflictType, string> = {
  customer_on_hold: "Customer on hold in the ERP",
  product_not_found: "Product not found in the ERP",
  price_mismatch: "Price does not match the ERP",
  address_problem: "Shipping address rejected",
  duplicate_order: "Order already exists in the ERP",
  erp_unreachable: "ERP unreachable, still retrying",
  other: "Other errors",
};

export const SEVERITY: Record<Severity, { label: string; tone: Tone }> = {
  high: { label: "High", tone: "danger" },
  medium: { label: "Medium", tone: "warning" },
  low: { label: "Low", tone: "neutral" },
};

const HOUR = 3_600_000;
const DAY = 24 * HOUR;

/** "Overdue 2d", "Due in 5h": the due time relative to when the board was read. */
export function describeDue(dueAt: string, asOf: string): { text: string; overdue: boolean } {
  const diff = new Date(dueAt).getTime() - new Date(asOf).getTime();
  const abs = Math.abs(diff);
  const span =
    abs >= DAY ? `${String(Math.floor(abs / DAY))}d` : `${String(Math.max(1, Math.floor(abs / HOUR)))}h`;
  return diff < 0 ? { text: `Overdue ${span}`, overdue: true } : { text: `Due in ${span}`, overdue: false };
}

function matchesText(g: ConflictGroup, q: string): boolean {
  const needle = q.toLowerCase();
  return [
    g.title,
    g.subsidiary.name,
    g.quote?.id ?? "",
    ...g.orders.flatMap((o) => [o.number, o.resellerName]),
  ]
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

/** The groups the filters let through, most urgent first. */
export function filterGroups(groups: ConflictGroup[], search: ConflictsSearch, me: string): ConflictGroup[] {
  return groups
    .filter((g) => (search.state === "resolved" ? g.state === "resolved" : g.state !== "resolved"))
    .filter((g) => !search.type || g.type === search.type)
    .filter((g) => !search.subsidiary || g.subsidiary.id === search.subsidiary)
    .filter((g) => {
      if (search.owner === "me") return g.owner === me;
      if (search.owner === "unassigned") return g.owner === null;
      return true;
    })
    .filter((g) => !search.q || matchesText(g, search.q))
    .sort((a, b) => a.dueAt.localeCompare(b.dueAt));
}

export interface BoardSummary {
  /** "5 causes · 135 orders" */
  title: string;
  /** "2 overdue · 4 unassigned · sorted by due time" */
  detail: string;
}

export function summarize(groups: ConflictGroup[], asOf: string): BoardSummary {
  const orders = groups.reduce((n, g) => n + g.orderCount, 0);
  const overdue = groups.filter((g) => g.state !== "resolved" && describeDue(g.dueAt, asOf).overdue).length;
  const unassigned = groups.filter((g) => g.owner === null).length;
  return {
    title: `${plural(groups.length, "cause")} · ${plural(orders, "order")}`,
    detail: `${String(overdue)} overdue · ${String(unassigned)} unassigned · sorted by due time`,
  };
}

/** The group to show on the right: the one in the URL if it exists, else the first listed. */
export function pickSelected(
  all: ConflictGroup[],
  listed: ConflictGroup[],
  id: string | undefined,
): ConflictGroup | undefined {
  return (id ? all.find((g) => g.id === id) : undefined) ?? listed[0];
}

export interface OrderRow extends ConflictOrderRef {
  group: ConflictGroup;
}

/** The orders of the listed groups, for the "Every order" view. */
export function everyOrder(groups: ConflictGroup[]): OrderRow[] {
  return groups.flatMap((group) => group.orders.map((o) => ({ ...o, group })));
}
