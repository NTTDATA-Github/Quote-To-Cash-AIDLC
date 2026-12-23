const longDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const clock = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false });

/** Today as an ISO date (yyyy-mm-dd) in the operator's time zone. */
export function todayIso(now = new Date()): string {
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${m}-${d}`;
}

/** True for a real calendar date written as yyyy-mm-dd. */
export function isIsoDate(text: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (!match) return false;
  const [, y, m, d] = match.map(Number);
  const date = new Date(y ?? 0, (m ?? 0) - 1, d);
  return date.getFullYear() === y && date.getMonth() === (m ?? 0) - 1 && date.getDate() === d;
}

/** "31 Dec 2026" from an ISO date, read as a calendar day (no time zone shift). */
export function formatDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return longDate.format(new Date(y ?? 0, (m ?? 1) - 1, d ?? 1));
}

/** "14:59" from an ISO date-time. */
export function formatTime(iso: string): string {
  return clock.format(new Date(iso));
}
