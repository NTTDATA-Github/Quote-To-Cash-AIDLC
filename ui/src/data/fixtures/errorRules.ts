/* FICTIONAL SAMPLE DATA. See ./erpTypes.ts. */
import type { ErrorRule, RetryPolicy } from "../types";

const STANDARD_RETRY: RetryPolicy = {
  scheduleMinutes: [1, 5, 15, 30],
  thenEveryMinutes: 60,
  giveUpAfterHours: 24,
  messagePath: "error.message.value",
};

const common = (prefix: string): ErrorRule[] => [
  {
    id: `${prefix}-401`,
    match: { statuses: [401] },
    action: "stop_alert",
    resellerMessage: null,
    silentNote: "Nothing; the order waits",
    builtIn: false,
  },
  {
    id: `${prefix}-400-missing`,
    match: { statuses: [400], messageContains: "does not exist" },
    action: "needs_decision",
    resellerMessage: "An item on this order is not available. Replace it and resubmit.",
    builtIn: false,
  },
  {
    id: `${prefix}-400`,
    match: { statuses: [400], otherwise: true },
    action: "needs_decision",
    resellerMessage: "Your supplier could not accept this order.",
    builtIn: false,
  },
  {
    id: `${prefix}-transient`,
    match: { statuses: [429, 500, 502, 503, 504, "TIMEOUT"] },
    action: "retry_backoff",
    resellerMessage: null,
    silentNote: "Nothing unless it lasts over 2 hours",
    builtIn: false,
  },
  {
    id: `${prefix}-timeout-after-send`,
    match: { statuses: ["TIMEOUT"], afterSending: true },
    action: "verify_then_decide",
    resellerMessage: null,
    silentNote: "Nothing",
    builtIn: true,
  },
];

export interface ErrorFixture {
  rules: ErrorRule[];
  retry: RetryPolicy;
}

export const errorFixtures: Record<string, ErrorFixture> = {
  "sap-s4": {
    rules: [
      {
        id: "sap-csrf",
        match: { statuses: [403], header: { name: "x-csrf-token", value: "Required" } },
        action: "refresh_token_retry_once",
        resellerMessage: null,
        silentNote: "Nothing (handled silently)",
        builtIn: true,
      },
      ...common("sap"),
    ],
    retry: STANDARD_RETRY,
  },
  netsuite: { rules: common("ns"), retry: { ...STANDARD_RETRY, messagePath: "o:errorDetails[0].detail" } },
  odoo: { rules: common("odoo"), retry: { ...STANDARD_RETRY, messagePath: "error.data.message" } },
};
