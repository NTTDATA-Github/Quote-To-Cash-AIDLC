const dayMonth = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

/** "4 Mar" from an ISO date. */
export function formatDay(iso: string): string {
  return dayMonth.format(new Date(iso));
}

/** "1 connection", "3 connections". */
export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}
