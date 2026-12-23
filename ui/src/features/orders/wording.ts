import type { Tone } from "@/components";
import type { OrderRange, OrderStatus } from "@/data/orders/types";

/** Operator wording and badge role for an order's status. */
export const ORDER_STATUS: Record<OrderStatus, { label: string; tone: Tone }> = {
  confirmed: { label: "Confirmed", tone: "success" },
  waiting: { label: "Waiting", tone: "warning" },
  rejected: { label: "Rejected", tone: "danger" },
  closed: { label: "Closed", tone: "neutral" },
  held: { label: "Held", tone: "warning" },
};

export const RANGE_LABEL: Record<OrderRange, string> = {
  "7d": "Last 7 days",
  "30d": "Last 30 days",
  "90d": "Last 90 days",
};

/** The design shows times in IST, the operations team's time zone. */
const TIME_ZONE = "Asia/Kolkata";
const ZONE_LABEL = "IST";

const time = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: TIME_ZONE });
const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: TIME_ZONE });

/** "14:52" */
export function formatTime(iso: string): string {
  return time.format(new Date(iso));
}

/** "7 Dec 14:52 IST" */
export function formatDayTime(iso: string): string {
  return `${day.format(new Date(iso))} ${formatTime(iso)} ${ZONE_LABEL}`;
}

const count = new Intl.NumberFormat("en-GB");

/** "1–25 of 12,480" */
export function pageCaption(page: number, pageSize: number, total: number): string {
  if (total === 0) return "0 of 0";
  const first = (page - 1) * pageSize + 1;
  const last = Math.min(page * pageSize, total);
  return `${count.format(first)}–${count.format(last)} of ${count.format(total)}`;
}
