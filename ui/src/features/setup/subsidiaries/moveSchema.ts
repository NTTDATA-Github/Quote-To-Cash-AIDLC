import { z } from "zod";
import type { ConnectionOption } from "@/data/subsidiaries/types";
import { isIsoDate } from "./dates";

const SALES_ORG = /^[A-Z0-9]{4}$/;
const TWO_CHARS = /^[A-Z0-9]{2}$/;

/** The Change (or first set) where orders go form. `today` is an ISO date; the
 * switch-over can't be earlier. `isFirstRoute` skips the switch-over date (first
 * assignment is immediate — BE-09: only *changing* an existing route needs approval). */
export function moveSchema(today: string, isFirstRoute: boolean, connections: ConnectionOption[]) {
  const pickMessage = isFirstRoute ? "Pick a connection." : "Pick the connection to move to.";
  return z
    .object({
      toConnectionId: z.string().min(1, pickMessage),
      switchOverOn: isFirstRoute
        ? z.string()
        : z
            .string()
            .refine(isIsoDate, "Pick a date.")
            .refine((d) => d >= today, "Pick today or a later date."),
      note: z.string().trim().max(500, "Keep it under 500 characters."),
      companyId: z.string(),
      salesOrg: z.string().trim().toUpperCase(),
      channel: z.string().trim().toUpperCase(),
      division: z.string().trim().toUpperCase(),
    })
    .superRefine((v, ctx) => {
      const c = connections.find((x) => x.id === v.toConnectionId);
      if (!c) {
        ctx.addIssue({ code: "custom", path: ["toConnectionId"], message: pickMessage });
        return;
      }
      if (c.companyKind === "sap") {
        if (!SALES_ORG.test(v.salesOrg)) {
          ctx.addIssue({ code: "custom", path: ["salesOrg"], message: "4 letters or digits, e.g. 1030" });
        }
        if (v.channel && !TWO_CHARS.test(v.channel)) {
          ctx.addIssue({ code: "custom", path: ["channel"], message: "2 letters or digits, e.g. 10" });
        }
        if (v.division && !TWO_CHARS.test(v.division)) {
          ctx.addIssue({ code: "custom", path: ["division"], message: "2 letters or digits, e.g. 00" });
        }
      } else if (!v.companyId.trim()) {
        ctx.addIssue({ code: "custom", path: ["companyId"], message: "Enter the ERP company ID." });
      }
    });
}

export type MoveFormValues = z.infer<ReturnType<typeof moveSchema>>;
