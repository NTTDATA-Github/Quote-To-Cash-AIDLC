import { z } from "zod";
import type { ErrorMatch, ErrorRule, ErrorRuleInput } from "@/data/types";
import { oneOf } from "@/lib/ids";
import { EDITABLE_ACTIONS } from "../wording";

type Status = ErrorMatch["statuses"][number];

/** Parses "400, 429, timeout" into statuses. Returns null if any part isn't valid. */
export function parseStatuses(text: string): Status[] | null {
  const parts = text
    .split(",")
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return null;
  const out: Status[] = [];
  for (const p of parts) {
    if (p.toLowerCase() === "timeout") {
      out.push("TIMEOUT");
      continue;
    }
    if (!/^\d{3}$/.test(p)) return null;
    const code = Number(p);
    if (code < 100 || code > 599) return null;
    out.push(code);
  }
  return [...new Set(out)];
}

export function formatStatuses(statuses: Status[]): string {
  return statuses.map((s) => (s === "TIMEOUT" ? "timeout" : String(s))).join(", ");
}

export const errorRuleSchema = z.object({
  statuses: z
    .string()
    .trim()
    .refine(
      (s) => parseStatuses(s) !== null,
      "Use HTTP status codes like 400 or 503, or the word timeout, separated by commas.",
    ),
  messageContains: z.string().trim().max(200, "Keep it under 200 characters."),
  action: z.enum(EDITABLE_ACTIONS),
  resellerMessage: z.string().trim().max(300, "Keep it under 300 characters."),
});

export type ErrorRuleFormValues = z.infer<typeof errorRuleSchema>;

export function toFormValues(rule?: ErrorRule): ErrorRuleFormValues {
  return {
    statuses: rule ? formatStatuses(rule.match.statuses) : "",
    messageContains: rule?.match.messageContains ?? "",
    action: (rule && oneOf(EDITABLE_ACTIONS, rule.action)) ?? "needs_decision",
    resellerMessage: rule?.resellerMessage ?? "",
  };
}

/** Builds the rule to save. Keeps parts of the match that the form doesn't edit. */
export function toRuleInput(values: ErrorRuleFormValues, existing?: ErrorRule): ErrorRuleInput {
  const statuses = parseStatuses(values.statuses) ?? [];
  const message = values.resellerMessage === "" ? null : values.resellerMessage;
  const match: ErrorMatch = { ...existing?.match, statuses };
  if (values.messageContains) match.messageContains = values.messageContains;
  else delete match.messageContains;
  return {
    match,
    action: values.action,
    resellerMessage: message,
    silentNote: message ? undefined : (existing?.silentNote ?? "Nothing"),
  };
}
