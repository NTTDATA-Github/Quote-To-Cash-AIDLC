import type { OrderDetail } from "@/data/orders/types";

function cell(value: string | number): string {
  const s = String(value);
  return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}

/** Rows to CSV text, quoting values that need it. Lines end with CRLF, as RFC 4180 asks. */
export function toCsv(rows: (string | number)[][]): string {
  return rows.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
}

/** The order's purchase order as the reseller sent it, one row per line. */
export function poCsv(order: OrderDetail): string {
  return toCsv([
    ["PO number", "Our order", "Reseller", "Line", "Product", "Reseller code", "Quantity"],
    ...order.lines.map((l, i) => [
      order.number,
      order.id,
      order.resellerName,
      i + 1,
      l.product,
      l.resellerCode,
      l.ordered,
    ]),
  ]);
}
