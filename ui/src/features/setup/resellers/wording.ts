import type { Tone } from "@/components";
import type {
  EndpointState,
  QuoteStatus,
  ResellerProblem,
  ResellerSummary,
  TestResult,
  UpdateType,
} from "@/data/resellers/types";
import { formatTime } from "../subsidiaries/dates";

export const UPDATE_LABEL: Record<UpdateType, string> = {
  confirmed: "Confirmed",
  shipped: "Shipped",
  invoiced: "Invoiced",
  cancelled: "Cancelled",
  needs_correction: "Needs correction",
};

export const QUOTE_STATUS: Record<QuoteStatus, { label: string; tone: Tone }> = {
  issued: { label: "Issued", tone: "progress" },
  accepted: { label: "Accepted", tone: "success" },
  expired: { label: "Expired", tone: "neutral" },
};

export const CURRENCIES = ["USD", "EUR", "CAD", "GBP"] as const;

export function problemBadge(p: ResellerProblem): { tone: Tone; label: string } {
  if (p.kind === "setup_missing") return { tone: "warning", label: "Setup missing" };
  return { tone: "danger", label: `${p.count} ${p.count === 1 ? "endpoint" : "endpoints"} failing` };
}

export function hasProblem(r: ResellerSummary): boolean {
  return r.problems.length > 0;
}

export function setupMissing(r: ResellerSummary): boolean {
  return r.problems.some((p) => p.kind === "setup_missing");
}

export interface ResellerFilters {
  search: string;
  hasProblem: boolean;
  setupMissing: boolean;
}

/** Each filter that is on narrows the list. Search matches the name or the reseller ID. */
export function filterResellers(list: ResellerSummary[], f: ResellerFilters): ResellerSummary[] {
  const q = f.search.trim().toLowerCase();
  return list.filter(
    (r) =>
      (!f.hasProblem || hasProblem(r)) &&
      (!f.setupMissing || setupMissing(r)) &&
      (!q || r.name.toLowerCase().includes(q) || r.id.includes(q)),
  );
}

export function endpointBadge(s: EndpointState): { tone: Tone; label: string } {
  if (s.kind === "delivering") return { tone: "success", label: "Delivering" };
  if (s.kind === "failing") {
    return { tone: "danger", label: s.since === null ? "Failing" : `Failing since ${formatTime(s.since)}` };
  }
  return { tone: "neutral", label: "Paused" };
}

export function endpointLine(s: EndpointState): string {
  if (s.kind === "delivering") {
    const last = s.lastUpdateAt ? `last update ${formatTime(s.lastUpdateAt)}` : "no updates yet";
    const rate = s.deliveredPercent7Days === null ? "Delivering" : `${s.deliveredPercent7Days}% delivered`;
    return `${rate} in the last 7 days · ${last}`;
  }
  if (s.kind === "failing") {
    const answer = s.answer === null ? "Failing" : `Answers ${s.answer}`;
    const retry =
      s.retryEveryMinutes === null || s.nextRetryAt === null
        ? "retried automatically"
        : `retried every ${s.retryEveryMinutes} minutes, next at ${formatTime(s.nextRetryAt)}`;
    return `${answer}. ${s.queued} updates queued, ${retry}.`;
  }
  return `Paused. ${s.queued} updates queued until you resume it.`;
}

export function testResultText(r: TestResult): string {
  if (r.ok) return `Test update delivered: answered ${r.answer ?? ""} in ${r.millis} ms.`;
  if (r.answer === null) return "Test update failed: couldn't reach it.";
  return `Test update failed: answered ${r.answer}.`;
}

const money = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** "NW-LAP-14 @ 1,180.00 USD". */
export function quoteLine(product: string, unitPrice: number, currency: string): string {
  return `${product} @ ${money.format(unitPrice)} ${currency}`;
}
