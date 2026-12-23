import type { PreparedRequest, RequestOrigin, UrlSegment } from "@/data/tester/types";

/** Shown instead of any secret. */
export const HIDDEN = "•••";

export const ORIGINS = ["connection", "setup", "order", "secret"] as const satisfies readonly RequestOrigin[];

/** Legend wording for where a part of the request comes from. `erpName` is the ERP type's name. */
export function originLabel(origin: RequestOrigin, erpName: string): string {
  switch (origin) {
    case "connection":
      return "From the connection";
    case "setup":
      return `From ${erpName} setup`;
    case "order":
      return "From this order";
    case "secret":
      return "Secret, never shown";
  }
}

export function urlText(segments: UrlSegment[]): string {
  return segments.map((s) => (s.origin === "secret" ? HIDDEN : s.text)).join("");
}

/** Wraps text in single quotes for a POSIX shell. */
export function shellQuote(text: string): string {
  return `'${text.replaceAll("'", `'\\''`)}'`;
}

/** The request as a cURL command. Secrets are replaced by •••, so it is safe to paste. */
export function toCurl(request: PreparedRequest): string {
  const args = [`curl -X ${request.operation.method} ${shellQuote(urlText(request.url))}`];
  for (const h of request.headers) args.push(`-H ${shellQuote(`${h.name}: ${h.value ?? HIDDEN}`)}`);
  if (request.body !== null) args.push(`--data ${shellQuote(request.body)}`);
  return args.join(" \\\n  ");
}
