import type { Tone } from "@/components";
import type {
  ChangeKind,
  CheckKind,
  CheckOutcome,
  ConnectionCheck,
  ConnectionDetail,
  ConnectionSummary,
  ErpCompany,
  OwnChange,
  RequestLimit,
  SecretInfo,
  SignInMethod,
  StatusPolling,
} from "@/data/connections/types";
import { formatDay, plural } from "@/lib/format";

const longDay = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const timeOfDay = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit" });

export function sameDay(a: Date, b: Date): boolean {
  return a.toDateString() === b.toDateString();
}

/** "4 Mar 2025". */
export function formatLongDay(iso: string): string {
  return longDay.format(new Date(iso));
}

/** "just now", "4 min ago", "3 h ago", else the day. */
export function ago(iso: string, now: Date): string {
  const minutes = Math.floor((now.getTime() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 24 * 60) return `${Math.floor(minutes / 60)} h ago`;
  return formatDay(iso);
}

/** "14:53" today, else the day. */
export function clock(iso: string, now: Date): string {
  const at = new Date(iso);
  return sameDay(at, now) ? timeOfDay.format(at) : formatDay(iso);
}

/** "production · 2 subsidiaries" or "sandbox · not live". */
export function listSubLabel(c: Pick<ConnectionSummary, "environment" | "live" | "subsidiaryCount">): string {
  return `${c.environment} · ${c.live ? plural(c.subsidiaryCount, "subsidiary", "subsidiaries") : "not live"}`;
}

/** "SAP S/4HANA · production · since 4 Mar 2025". */
export function sinceLine(c: Pick<ConnectionDetail, "typeName" | "environment" | "since">): string {
  return `${c.typeName} · ${c.environment} · ${c.since ? `since ${formatLongDay(c.since)}` : "not live yet"}`;
}

/** Connections grouped by ERP type, in the order the types first appear. */
export function groupByType<T extends Pick<ConnectionSummary, "typeName">>(
  list: T[],
): { typeName: string; items: T[] }[] {
  const groups: { typeName: string; items: T[] }[] = [];
  for (const item of list) {
    const group = groups.find((g) => g.typeName === item.typeName);
    if (group) group.items.push(item);
    else groups.push({ typeName: item.typeName, items: [item] });
  }
  return groups;
}

export const CHECK_BADGE: Record<CheckOutcome, { label: string; tone: Tone }> = {
  passed: { label: "Passing", tone: "success" },
  failed: { label: "Failing", tone: "danger" },
  not_run: { label: "Not run", tone: "neutral" },
};

export function checkLabel(kind: CheckKind, erp: string): string {
  switch (kind) {
    case "sign_in":
      return "Sign-in";
    case "reachable":
      return `${erp} is reachable`;
    case "sending":
      return "Sending orders";
    case "reading":
      return "Reading updates";
  }
}

export function checkDetail(check: ConnectionCheck, method: SignInMethod, now: Date): string {
  if (check.note) return check.note;
  switch (check.kind) {
    case "sign_in":
      if (!check.at) return "Not tried yet";
      return `${method === "password" ? "Signed in" : "Token fetched"} ${ago(check.at, now)}`;
    case "reachable":
      return check.answerMs === undefined ? "Not tried yet" : `Answered in ${check.answerMs} ms`;
    case "sending":
      return check.at ? `Last order ${clock(check.at, now)}` : "No orders sent yet";
    case "reading":
      return check.at ? `Last read ${clock(check.at, now)}` : "Nothing read yet";
  }
}

const CHANGE_KIND: Record<ChangeKind, string> = {
  field_mapping: "Field mapping",
  status_rule: "Status rule",
  error_rule: "Error rule",
};

/** "Field mapping · added 4 Mar by a.rao". */
export function changeCaption(change: OwnChange): string {
  let state: string;
  if (change.state === "waiting_for_approval") state = "draft, waiting for approval";
  else if (change.kind === "status_rule") state = "checked before the standard rules";
  else state = `added ${formatDay(change.addedAt)} by ${change.addedBy}`;
  return `${CHANGE_KIND[change.kind]} · ${state}`;
}

export const SIGN_IN_METHOD: Record<SignInMethod, string> = {
  oauth_client_credentials: "OAuth 2.0 app login",
  password: "Username and password",
};

/** "Saved 2 Dec by a.rao · ••a91f" or "Saved today by you · ••1234". */
export function secretText(secret: SecretInfo | null, now: Date): string {
  if (!secret) return "Not saved yet";
  const day = sameDay(new Date(secret.savedAt), now) ? "today" : formatDay(secret.savedAt);
  const by = secret.savedByYou ? "you" : secret.savedBy;
  return `Saved ${day} by ${by} · ••${secret.last4}`;
}

export function erpCompanyHeader(kind: ErpCompany["kind"] | undefined, erp: string): string {
  switch (kind) {
    case "sap_sales_area":
      return `ERP company (${erp} sales area)`;
    case "netsuite_subsidiary":
      return `ERP company (${erp} subsidiary ID)`;
    case "odoo_company":
      return `ERP company (${erp} company)`;
    case undefined:
      return "ERP company";
  }
}

export function describeLimit(limit: RequestLimit): string {
  return `${limit.inUse} in use`;
}

/** "186 open orders, read 50 at a time every 15 minutes. Orders older than …". */
export function describePolling(p: StatusPolling): string {
  return (
    `${plural(p.openOrders, "open order")}, read ${p.batchSize} at a time every ${p.everyMinutes} minutes. ` +
    `Orders older than ${p.olderThanDays} days are read every ${plural(p.olderEveryHours, "hour")}; ` +
    "closed orders are not read."
  );
}
