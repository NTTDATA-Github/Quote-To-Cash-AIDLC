import { z } from "zod";
import type { AddSubsidiaryInput, ConnectionOption } from "@/data/subsidiaries/types";

const SALES_ORG = /^[A-Z0-9]{4}$/;
const TWO_CHARS = /^[A-Z0-9]{2}$/;

/** The first ERP company no subsidiary uses yet, or "" if there is none. */
export function firstFreeCompany(c: ConnectionOption | undefined): string {
  return c?.companies.find((co) => co.usedBy === null)?.id ?? "";
}

/** The Add subsidiary form. What the ERP company needs depends on the picked connection. */
export function addSubsidiarySchema(connections: ConnectionOption[]) {
  return z
    .object({
      name: z.string().trim().min(1, "Enter the company name.").max(120, "Keep it under 120 characters."),
      country: z.string().min(1),
      language: z.string().min(1),
      timeZone: z.string().min(1),
      currency: z
        .string()
        .trim()
        .toUpperCase()
        .regex(/^[A-Z]{3}$/, "3-letter code, e.g. USD"),
      connectionId: z.string().min(1, "Pick an ERP connection."),
      companyId: z.string(),
      salesOrg: z.string().trim().toUpperCase(),
      channel: z.string().trim().toUpperCase(),
      division: z.string().trim().toUpperCase(),
    })
    .superRefine((v, ctx) => {
      const c = connections.find((x) => x.id === v.connectionId);
      if (!c) {
        ctx.addIssue({ code: "custom", path: ["connectionId"], message: "Pick an ERP connection." });
        return;
      }
      if (c.companyKind === "list") {
        // The real backend has no live company directory to pick from (BE-09's report)
        // — `companies` is only ever populated for the fixture store, where this check
        // still applies; otherwise it's free text, just required.
        if (c.companies.length > 0) {
          const co = c.companies.find((x) => x.id === v.companyId);
          if (!co || co.usedBy) {
            ctx.addIssue({
              code: "custom",
              path: ["companyId"],
              message: "Pick an ERP company that no other subsidiary uses.",
            });
          }
        } else if (!v.companyId.trim()) {
          ctx.addIssue({ code: "custom", path: ["companyId"], message: "Enter the ERP company ID." });
        }
        return;
      }
      if (!SALES_ORG.test(v.salesOrg)) {
        ctx.addIssue({ code: "custom", path: ["salesOrg"], message: "4 letters or digits, e.g. 1030" });
      }
      if (!TWO_CHARS.test(v.channel)) {
        ctx.addIssue({ code: "custom", path: ["channel"], message: "2 letters or digits, e.g. 10" });
      }
      if (!TWO_CHARS.test(v.division)) {
        ctx.addIssue({ code: "custom", path: ["division"], message: "2 letters or digits, e.g. 00" });
      }
    });
}

export type AddSubsidiaryFormValues = z.infer<ReturnType<typeof addSubsidiarySchema>>;

export function toAddInput(v: AddSubsidiaryFormValues, c: ConnectionOption): AddSubsidiaryInput {
  return {
    name: v.name,
    country: v.country,
    language: v.language,
    timeZone: v.timeZone,
    currency: v.currency,
    connectionId: c.id,
    company:
      c.companyKind === "list"
        ? { kind: "list", companyId: v.companyId }
        : { kind: "sap", salesOrg: v.salesOrg, channel: v.channel, division: v.division },
  };
}
