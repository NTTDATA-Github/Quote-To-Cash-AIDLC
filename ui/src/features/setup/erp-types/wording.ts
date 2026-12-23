import type { Tone } from "@/components";
import type { ConditionOp, ErrorAction, RetryPolicy, RuleOutcome } from "@/data/types";

/** What resellers see for each rule outcome, with its badge role. */
export const OUTCOME: Record<RuleOutcome, { label: string; tone: Tone }> = {
  CONFIRMED: { label: "Confirmed", tone: "success" },
  CLOSED: { label: "Closed", tone: "neutral" },
  CANCELLED: { label: "Cancelled", tone: "danger" },
  NO_CHANGE: { label: "No change", tone: "neutral" },
};

export const OUTCOMES = Object.keys(OUTCOME) as RuleOutcome[];

export const OPERATOR: Record<ConditionOp, { label: string; takesValues: boolean }> = {
  any_of: { label: "is any of", takesValues: true },
  none_of: { label: "is none of", takesValues: true },
  empty: { label: "is empty", takesValues: false },
  not_empty: { label: "is not empty", takesValues: false },
  contains: { label: "contains", takesValues: true },
  gt: { label: "greater than", takesValues: true },
  lt: { label: "less than", takesValues: true },
};

export const OPERATORS = Object.keys(OPERATOR) as ConditionOp[];

/** How an error is handled. `erp` is the ERP's short name, for example "SAP". */
export function actionLabel(action: ErrorAction, erp: string): { label: string; tone: Tone } {
  switch (action) {
    case "refresh_token_retry_once":
      return { label: "Get a new token, retry once", tone: "progress" };
    case "stop_alert":
      return { label: "Stop and alert", tone: "danger" };
    case "needs_decision":
      return { label: "Stop, needs a decision", tone: "danger" };
    case "retry_backoff":
      return { label: "Retry with backoff", tone: "warning" };
    case "verify_then_decide":
      return { label: `Check ${erp} first, then decide`, tone: "warning" };
  }
}

/** Actions an operator can choose. The others come from the API style. */
export const EDITABLE_ACTIONS = [
  "stop_alert",
  "needs_decision",
  "retry_backoff",
] as const satisfies readonly ErrorAction[];

function duration(minutes: number): string {
  if (minutes % 60 === 0) {
    const h = minutes / 60;
    return h === 1 ? "hour" : `${h} hours`;
  }
  return `${minutes} minutes`;
}

/** "1, 5, 15, 30 minutes, then every hour". */
export function describeSchedule(p: RetryPolicy): string {
  return `${p.scheduleMinutes.join(", ")} minutes, then every ${duration(p.thenEveryMinutes)}`;
}

export function describeGiveUp(p: RetryPolicy): string {
  return `${p.giveUpAfterHours} hours, then it becomes a conflict`;
}
