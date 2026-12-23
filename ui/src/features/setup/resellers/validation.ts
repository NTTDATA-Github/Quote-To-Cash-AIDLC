import { z } from "zod";
import { MAX_ENDPOINTS, UPDATE_TYPES } from "@/data/resellers/types";
import { isIsoDate } from "../subsidiaries/dates";

export const RESELLER_ID_MAX = 40;
const CUSTOMER_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$/;
const PRICE = /^\d{1,9}(\.\d{1,2})?$/;

/** Why a reseller ID can't be used, or null if it can. IDs are permanent, so the rules are strict. */
export function resellerIdProblem(id: string): string | null {
  if (!id.startsWith("tnt_")) return "Start with tnt_.";
  if (id.length === 4) return "Add at least one character after tnt_.";
  if (!/^[a-z0-9_]+$/.test(id)) return "Use lowercase letters, digits and _ only.";
  if (id.length > RESELLER_ID_MAX) return `Keep it to ${RESELLER_ID_MAX} characters or fewer.`;
  return null;
}

/** A reseller ID made from the name: "Harbor Office Supply" becomes tnt_harbor_office_supply. */
export function suggestResellerId(name: string): string {
  const slug = name
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, RESELLER_ID_MAX - 4)
    .replace(/_+$/, "");
  return slug ? `tnt_${slug}` : "";
}

/** True for a full https:// address with a host. */
export function isHttpsUrl(text: string): boolean {
  try {
    const url = new URL(text);
    return url.protocol === "https:" && url.hostname.includes(".");
  } catch {
    return false;
  }
}

export function isCustomerId(text: string): boolean {
  return CUSTOMER_ID.test(text);
}

const HTTPS_MESSAGE = "Use a full https:// address.";
const CUSTOMER_ID_MESSAGE = "Letters, digits, . _ or -, up to 40 characters.";

export const urlSchema = z.string().trim().refine(isHttpsUrl, HTTPS_MESSAGE);

/** An ERP customer ID that may be left empty: orders are held until it is set. */
export const optionalCustomerIdSchema = z
  .string()
  .trim()
  .refine((v) => v === "" || isCustomerId(v), CUSTOMER_ID_MESSAGE);

export const customerIdSchema = z.string().trim().refine(isCustomerId, CUSTOMER_ID_MESSAGE);

export const registerSchema = z
  .object({
    name: z.string().trim().min(1, "Enter the reseller's name.").max(120, "Keep it under 120 characters."),
    resellerId: z.string().superRefine((id, ctx) => {
      const problem = resellerIdProblem(id);
      if (problem) ctx.addIssue({ code: "custom", message: problem });
    }),
    contactEmail: z.string().trim().email("Enter an email address like orders@example.com."),
    buysFrom: z
      .array(
        z.object({
          subsidiaryId: z.string().min(1, "Pick a subsidiary."),
          erpCustomerId: optionalCustomerIdSchema,
        }),
      )
      .min(1, "Add at least one subsidiary.")
      .superRefine((rows, ctx) => {
        rows.forEach((r, i) => {
          if (r.subsidiaryId && rows.findIndex((x) => x.subsidiaryId === r.subsidiaryId) < i) {
            ctx.addIssue({ code: "custom", path: [i, "subsidiaryId"], message: "Already in the list." });
          }
        });
      }),
    endpoints: z
      .array(
        z.object({
          url: z
            .string()
            .trim()
            .refine((v) => v === "" || isHttpsUrl(v), HTTPS_MESSAGE),
        }),
      )
      .max(MAX_ENDPOINTS, `Up to ${MAX_ENDPOINTS} endpoints.`),
    updateTypes: z.array(z.enum(UPDATE_TYPES)),
    orderApi: z.boolean(),
    orderFiles: z.boolean(),
  })
  .refine((v) => v.orderApi || v.orderFiles, {
    path: ["orderApi"],
    message: "Pick at least one way they send orders.",
  });

export type RegisterFormValues = z.infer<typeof registerSchema>;

/** The Issue quote form. `today` is an ISO date; a quote can't expire before it. */
export function quoteSchema(today: string) {
  return z.object({
    subsidiaryId: z.string().min(1, "Pick a subsidiary."),
    product: z.string().trim().min(1, "Enter the product code.").max(40, "Keep it to 40 characters."),
    unitPrice: z
      .string()
      .trim()
      .refine((v) => PRICE.test(v) && Number(v) > 0, "Enter a price like 19.99, more than 0."),
    currency: z.string().length(3),
    validUntil: z
      .string()
      .refine(isIsoDate, "Pick a date.")
      .refine((d) => d >= today, "Pick today or a later date."),
  });
}

export type QuoteFormValues = z.infer<ReturnType<typeof quoteSchema>>;
