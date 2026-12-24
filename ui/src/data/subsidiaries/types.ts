/*
 * What the operator GraphQL API will return for subsidiaries and the ERP connections they
 * can use. Dates are ISO 8601 strings; screens format them.
 */
import type { ConnectionHealth, Id } from "@/data/types";

export type ErpTypeId = "sap-s4" | "netsuite" | "odoo";

/**
 * How a connection names its ERP companies: "list" ERPs (NetSuite, Odoo) can be read,
 * SAP sales areas are typed in.
 */
export type CompanyKind = "list" | "sap";

/** An ERP company read from a list-type ERP. */
export interface ErpCompany {
  id: string;
  name: string;
  currency: string;
  /** Which subsidiary already uses it, if any. Each ERP company belongs to one subsidiary. */
  usedBy: { id: Id; name: string } | null;
}

/** An ERP connection as a subsidiary sees it: for pickers and the "Where its orders go" section. */
export interface ConnectionOption {
  id: Id;
  name: string;
  typeId: ErpTypeId;
  /** "SAP S/4HANA", "NetSuite", "Odoo". */
  typeName: string;
  /** How operators refer to the ERP in sentences, for example "NetSuite". */
  erpShortName: string;
  environment: string;
  health: ConnectionHealth;
  companyKind: CompanyKind;
  /** What the ERP calls a company, for example "NetSuite subsidiary ID". */
  companyLabel: string;
  /** Empty for SAP, which has no list we can read. */
  companies: ErpCompany[];
  /** Currency of orders through this connection when the ERP company has none of its own (SAP). */
  currency: string;
  /** Who owns the product codes, for example "NetSuite account 1234567". */
  productOwner: string;
  /** The live status rules version of the connection's ERP type. */
  statusRulesVersion: number;
  subsidiaryCount: number;
}

export interface SapSalesArea {
  salesOrg: string;
  channel: string | null;
  division: string | null;
}

/** Which ERP company a subsidiary's orders are created under. */
export type ErpCompanyRef = { kind: "list"; companyId: string } | ({ kind: "sap" } & SapSalesArea);

export type SubsidiaryProblem =
  | { kind: "held"; count: number }
  /** The connection can't take orders, so new orders wait. */
  | { kind: "waiting" };

export type SubsidiaryStatus = "receiving" | "paused";

export interface SubsidiarySummary {
  id: Id;
  name: string;
  /** Null until the subsidiary has an ERP route — `createSubsidiary` and `setErpRoute`
   * are separate backend calls, so a freshly created subsidiary can briefly have none. */
  connectionId: Id | null;
  connectionName: string | null;
  company: ErpCompanyRef | null;
  status: SubsidiaryStatus;
  problems: SubsidiaryProblem[];
}

export interface ResellerUse {
  resellerName: string;
  /** Null when not set yet: orders from this reseller are held. */
  erpCustomerId: string | null;
  orders30Days: number;
}

/** A requested move to another connection. It changes nothing until it is approved. */
export interface PendingMove {
  toConnectionId: Id;
  toConnectionName: string;
  /** ISO date (yyyy-mm-dd). */
  switchOverOn: string;
  note: string;
}

export interface SubsidiaryDetail extends SubsidiarySummary {
  /** The subsidiary ID resellers and APIs use. */
  displayId: string;
  /** ISO 3166 alpha-2 code. */
  country: string;
  /** BCP 47 tag of the language resellers get. */
  language: string;
  timeZone: string;
  currency: string;
  location: { id: string; name: string } | null;
  connection: ConnectionOption | null;
  /** Other subsidiaries on the same connection. */
  sharedWith: { id: Id; name: string }[];
  /** The ERP's own name for the company, when it could be checked. */
  companyNameInErp: string | null;
  pendingMove: PendingMove | null;
  resellers: { total: number; top: ResellerUse[] };
  /** Product codes are shared by every subsidiary on the connection. */
  products: { matched: number; unmatched: string[] };
}

export interface AddSubsidiaryInput {
  name: string;
  country: string;
  language: string;
  timeZone: string;
  /** Typed in, not derived: the real backend tracks no per-ERP-company currency to
   * read it from (BE-09's report) — the fixture store still derives its own display
   * value from the picked ERP company, for its own internal consistency. */
  currency: string;
  connectionId: Id;
  company: ErpCompanyRef;
}

/** Sets a subsidiary's first ERP route — immediate, no approval (the backend only
 * requires approval for *changing* an existing route). */
export interface SetRouteInput {
  subsidiaryId: Id;
  connectionId: Id;
  company: ErpCompanyRef;
}

export interface RequestMoveInput {
  subsidiaryId: Id;
  toConnectionId: Id;
  /** Which ERP company the subsidiary uses on the new connection — required by the
   * backend's `requestSubsidiaryMove` (BE-09: the fixture UI used to omit this). */
  company: ErpCompanyRef;
  switchOverOn: string;
  note: string;
}
