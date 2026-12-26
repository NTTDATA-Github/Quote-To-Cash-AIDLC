import { z } from "zod";
import type {
  ConnectionDraft,
  ConnectionSubsidiary,
  DraftPatch,
  Environment,
  ErpCompany,
} from "@/data/connections/types";
import type { Id } from "@/data/types";
import { newId, oneOf } from "@/lib/ids";

export const ENVIRONMENTS = ["sandbox", "production"] as const satisfies readonly Environment[];
export const SIGN_IN_METHODS = ["password"] as const;

const required = (message: string) => z.string().trim().min(1, message);

/** True for an https:// address with a host. */
export function isHttpsUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname.includes(".");
  } catch {
    return false;
  }
}

/** True for "" or a real yyyy-mm-dd date that hasn't passed. */
export function isOptionalFutureDate(value: string, today: Date): boolean {
  if (value === "") return true;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return false;
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return date >= start;
}

// ---------- Step 1 ----------

export const chooseErpSchema = z.object({ typeId: required("Pick your ERP to continue.") });
export type ChooseErpValues = z.infer<typeof chooseErpSchema>;

// ---------- Step 2 ----------

export const nameAddressSchema = z.object({
  name: required("Give the connection a name.").max(80, "Keep it under 80 characters."),
  address: z
    .string()
    .trim()
    .refine(
      isHttpsUrl,
      "Enter the full address, starting with https://, for example https://my-erp.example.com",
    ),
  environment: z
    .string()
    .refine((v) => oneOf(ENVIRONMENTS, v) !== undefined, "Choose a test or a live system."),
});
export type NameAddressValues = z.infer<typeof nameAddressSchema>;

export function toNameAddressPatch(values: NameAddressValues): DraftPatch {
  return { name: values.name, address: values.address, environment: oneOf(ENVIRONMENTS, values.environment) };
}

// ---------- Step 3 ----------

/** Odoo's JSON-RPC sign-in needs a database name the other ERPs don't ask for (BE-33) —
 * NetSuite's real auth can't be verified by this wizard at all (its auth_type is `NONE`,
 * a per-request OAuth1 signature, same documented limit a registered NetSuite
 * connection's own "test connection" already has). */
export function needsDatabase(typeId: Id): boolean {
  return typeId === "odoo";
}

export function signInSchema(typeId: Id) {
  return z.object({
    method: z.enum(SIGN_IN_METHODS),
    loginUrl: z.string().trim(),
    appId: required("Enter the app ID or user name.").max(120, "Keep it under 120 characters."),
    database: needsDatabase(typeId)
      ? required("Enter the database name.").max(120, "Keep it under 120 characters.")
      : z.string().max(120, "Keep it under 120 characters."),
    /** Typed only to test sign-in; never saved in the draft. */
    secret: z.string().max(512, "That is longer than any secret we accept."),
    secretExpiresOn: z
      .string()
      .refine((v) => isOptionalFutureDate(v, new Date()), "Pick a date that hasn't passed yet."),
    secretSaved: z.boolean().refine((v) => v, "Save and test sign-in before you continue."),
  });
}
export type SignInValues = z.infer<ReturnType<typeof signInSchema>>;

/** What "Save and test sign-in" needs before it can try — the real check (BE-33) is what
 * actually proves it's correct, so this only rules out an empty field. */
export const secretToTestSchema = z
  .string()
  .min(1, "Enter the secret.")
  .refine((s) => s.trim() === s, "Remove the spaces at the start or end.");

/** The sign-in details last tested; continuing with other details needs a new test. */
export function signInChanged(values: SignInValues, draft: ConnectionDraft): boolean {
  return values.appId !== draft.signIn.appId || values.database !== (draft.signIn.database ?? "");
}

export function toSignInPatch(values: SignInValues): DraftPatch {
  return {
    signIn: {
      method: values.method,
      loginUrl: "",
      appId: values.appId,
      database: values.database || null,
      secretExpiresOn: values.secretExpiresOn || null,
    },
  };
}

export const inviteSchema = z.object({
  email: z.string().trim().email("Enter your colleague's email address."),
});
export type InviteValues = z.infer<typeof inviteSchema>;

// ---------- Step 4 ----------

export interface SubsidiaryRow {
  id: Id;
  name: string;
  salesOrg: string;
  channel: string;
  division: string;
  subsidiaryId: string;
}

export function emptySubsidiaryRow(): SubsidiaryRow {
  return { id: newId("sub"), name: "", salesOrg: "", channel: "", division: "", subsidiaryId: "" };
}

export function toSubsidiaryRows(subsidiaries: ConnectionSubsidiary[]): SubsidiaryRow[] {
  return subsidiaries.map((s) => {
    const row = { ...emptySubsidiaryRow(), id: s.id, name: s.name };
    const c = s.erpCompany;
    if (c.kind === "sap_sales_area")
      return { ...row, salesOrg: c.salesOrg, channel: c.channel, division: c.division };
    if (c.kind === "netsuite_subsidiary") return { ...row, subsidiaryId: c.subsidiaryId };
    return { ...row, subsidiaryId: c.companyId };
  });
}

const CODE_RULES = {
  salesOrg: { pattern: /^[A-Za-z0-9]{4}$/, message: "4 letters or digits" },
  channel: { pattern: /^[A-Za-z0-9]{2}$/, message: "2 letters or digits" },
  division: { pattern: /^[A-Za-z0-9]{2}$/, message: "2 letters or digits" },
  subsidiaryId: { pattern: /^\d{1,6}$/, message: "Digits only" },
} as const;

/** The codes each ERP needs for a subsidiary. */
export function codeFieldsFor(typeId: Id): (keyof typeof CODE_RULES)[] {
  return typeId === "sap-s4" ? ["salesOrg", "channel", "division"] : ["subsidiaryId"];
}

export function subsidiariesSchema(typeId: Id) {
  const fields = codeFieldsFor(typeId);
  return z.object({
    rows: z
      .array(
        z
          .object({
            id: z.string(),
            name: z
              .string()
              .trim()
              .min(1, "Enter the subsidiary's name")
              .max(80, "Keep it under 80 characters"),
            salesOrg: z.string().trim(),
            channel: z.string().trim(),
            division: z.string().trim(),
            subsidiaryId: z.string().trim(),
          })
          .superRefine((row, ctx) => {
            for (const f of fields) {
              if (!CODE_RULES[f].pattern.test(row[f])) {
                ctx.addIssue({ code: z.ZodIssueCode.custom, path: [f], message: CODE_RULES[f].message });
              }
            }
          }),
      )
      .min(1, "Add at least one subsidiary."),
  });
}
export type SubsidiariesValues = z.infer<ReturnType<typeof subsidiariesSchema>>;

function erpCompanyFor(r: SubsidiaryRow, typeId: Id): ErpCompany {
  if (typeId === "sap-s4") {
    return {
      kind: "sap_sales_area",
      salesOrg: r.salesOrg.toUpperCase(),
      channel: r.channel.toUpperCase(),
      division: r.division.toUpperCase(),
    };
  }
  if (typeId === "netsuite") return { kind: "netsuite_subsidiary", subsidiaryId: r.subsidiaryId };
  return { kind: "odoo_company", companyId: r.subsidiaryId };
}

export function toSubsidiariesPatch(values: SubsidiariesValues, typeId: Id): DraftPatch {
  return {
    subsidiaries: values.rows.map((r) => ({
      id: r.id,
      name: r.name,
      erpCompany: erpCompanyFor(r, typeId),
    })),
  };
}

// ---------- Step 5 ----------

export const mappingSchema = z.object({ mapping: z.enum(["standard", "custom"]) });
export type MappingValues = z.infer<typeof mappingSchema>;
