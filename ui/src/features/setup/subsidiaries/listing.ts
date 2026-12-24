import type { Tone } from "@/components";
import type { ErpCompanyRef, SubsidiaryProblem, SubsidiarySummary } from "@/data/subsidiaries/types";

export const GROUPINGS = ["connection", "none"] as const;
export type Grouping = (typeof GROUPINGS)[number];

export interface ListFilters {
  search: string;
  grouping: Grouping;
  needsSetup: boolean;
}

export const PAGE_SIZE = 25;

/** A subsidiary needs setup when something stops its orders: held orders or a connection that can't take them. */
export function needsSetup(s: SubsidiarySummary): boolean {
  return s.problems.length > 0;
}

/** Filters, then orders the list: by connection (in first-seen order) or by name. */
export function filterSubsidiaries(list: SubsidiarySummary[], filters: ListFilters): SubsidiarySummary[] {
  const q = filters.search.trim().toLowerCase();
  const kept = list.filter(
    (s) => (!filters.needsSetup || needsSetup(s)) && (!q || s.name.toLowerCase().includes(q)),
  );
  if (filters.grouping === "none") return [...kept].sort((a, b) => a.name.localeCompare(b.name));
  return groupByConnection(kept).flatMap((g) => g.items);
}

export interface ConnectionGroup {
  connectionId: string;
  connectionName: string;
  items: SubsidiarySummary[];
}

/** Groups by connection, keeping the order in which connections first appear. An
 * unrouted subsidiary (no `connectionId` yet) groups under its own "Not routed yet". */
export function groupByConnection(list: SubsidiarySummary[]): ConnectionGroup[] {
  const groups = new Map<string, ConnectionGroup>();
  for (const s of list) {
    const key = s.connectionId ?? "";
    const g = groups.get(key);
    if (g) g.items.push(s);
    else
      groups.set(key, {
        connectionId: key,
        connectionName: s.connectionName ?? "Not routed yet",
        items: [s],
      });
  }
  return [...groups.values()];
}

/** "ERP company 4", or for SAP "ERP company: sales org 1010, ch 20". */
export function companyText(ref: ErpCompanyRef | null): string {
  if (ref === null) return "Not routed yet";
  if (ref.kind === "list") return `ERP company ${ref.companyId}`;
  return `ERP company: sales org ${ref.salesOrg}${ref.channel ? `, ch ${ref.channel}` : ""}`;
}

/** The full SAP sales area or the ERP company ID, for the detail view. */
export function companyValue(ref: ErpCompanyRef | null): string {
  if (ref === null) return "—";
  if (ref.kind === "list") return ref.companyId;
  return [
    `Sales org ${ref.salesOrg}`,
    ref.channel && `channel ${ref.channel}`,
    ref.division && `division ${ref.division}`,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function problemBadge(p: SubsidiaryProblem): { tone: Tone; label: string } {
  if (p.kind === "held") return { tone: "warning", label: `${p.count} held` };
  return { tone: "danger", label: "Waiting" };
}

/** "1–8 of 8 subsidiaries". */
export function pageCaption(page: number, pageSize: number, total: number, noun: string): string {
  if (total === 0) return `0 ${noun}`;
  const first = page * pageSize + 1;
  const last = Math.min(total, (page + 1) * pageSize);
  return `${first}–${last} of ${total.toLocaleString("en-US")} ${noun}`;
}

/** "A", "A and B", "A, B and C". */
export function joinNames(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}`;
}
