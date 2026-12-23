/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import type { ConnectionHealth, Id } from "@/data/types";
import type {
  CompanyKind,
  ErpCompanyRef,
  ErpTypeId,
  PendingMove,
  ResellerUse,
  SubsidiaryStatus,
} from "./types";

/** A connection as the fixture store keeps it. Company use and counts are derived from subsidiaries. */
export interface ConnectionRecord {
  id: Id;
  name: string;
  typeId: ErpTypeId;
  typeName: string;
  erpShortName: string;
  environment: string;
  health: ConnectionHealth;
  companyKind: CompanyKind;
  companyLabel: string;
  companies: { id: string; name: string; currency: string }[];
  currency: string;
  productOwner: string;
  statusRulesVersion: number;
  products: { matched: number; unmatched: string[] };
}

export interface SubsidiaryRecord {
  id: Id;
  name: string;
  displayId: string;
  connectionId: Id;
  company: ErpCompanyRef;
  status: SubsidiaryStatus;
  country: string;
  language: string;
  timeZone: string;
  location: { id: string; name: string } | null;
  heldOrders: number;
  pendingMove: PendingMove | null;
  resellers: ResellerUse[];
}

export const connectionFixtures: ConnectionRecord[] = [
  {
    id: "ns-1234567",
    name: "NetSuite 1234567",
    typeId: "netsuite",
    typeName: "NetSuite",
    erpShortName: "NetSuite",
    environment: "production",
    health: "working",
    companyKind: "list",
    companyLabel: "NetSuite subsidiary ID",
    companies: [
      { id: "1", name: "NetSuite Distribution", currency: "USD" },
      { id: "4", name: "Meridian Wholesale Group", currency: "USD" },
      { id: "7", name: "Cascade Trading Partners", currency: "USD" },
      { id: "9", name: "Harbor Supply Co.", currency: "USD" },
    ],
    currency: "USD",
    productOwner: "NetSuite account 1234567",
    statusRulesVersion: 3,
    products: { matched: 142, unmatched: ["NW-MON-27"] },
  },
  {
    id: "ns-7654321",
    name: "NetSuite 7654321",
    typeId: "netsuite",
    typeName: "NetSuite",
    erpShortName: "NetSuite",
    environment: "production",
    health: "working",
    companyKind: "list",
    companyLabel: "NetSuite subsidiary ID",
    companies: [
      { id: "1", name: "Brightline Wholesale Co.", currency: "USD" },
      { id: "3", name: "Brightline Canada", currency: "CAD" },
    ],
    currency: "USD",
    productOwner: "NetSuite account 7654321",
    statusRulesVersion: 3,
    products: { matched: 88, unmatched: [] },
  },
  {
    id: "sap-eu",
    name: "Northwind SAP, EU",
    typeId: "sap-s4",
    typeName: "SAP S/4HANA",
    erpShortName: "SAP",
    environment: "production",
    health: "working",
    companyKind: "sap",
    companyLabel: "SAP sales area",
    companies: [],
    currency: "EUR",
    productOwner: "Northwind SAP, EU",
    statusRulesVersion: 1,
    products: { matched: 310, unmatched: [] },
  },
  {
    id: "sap-us",
    name: "Northwind SAP, US",
    typeId: "sap-s4",
    typeName: "SAP S/4HANA",
    erpShortName: "SAP",
    environment: "production",
    health: "cant_sign_in",
    companyKind: "sap",
    companyLabel: "SAP sales area",
    companies: [],
    currency: "USD",
    productOwner: "Northwind SAP, US",
    statusRulesVersion: 1,
    products: { matched: 205, unmatched: [] },
  },
  {
    id: "northstar-odoo",
    name: "Northstar Odoo",
    typeId: "odoo",
    typeName: "Odoo",
    erpShortName: "Odoo",
    environment: "production",
    health: "working",
    companyKind: "list",
    companyLabel: "Odoo company ID",
    companies: [
      { id: "1", name: "Northstar Distribution", currency: "USD" },
      { id: "2", name: "Northstar Canada", currency: "CAD" },
    ],
    currency: "USD",
    productOwner: "Northstar Odoo",
    statusRulesVersion: 1,
    products: { matched: 64, unmatched: [] },
  },
];

/** Fill-in rows so Meridian has the 46 resellers the design mentions. All fictional. */
function sampleResellers(count: number): ResellerUse[] {
  return Array.from({ length: count }, (_, i) => ({
    resellerName: `Sample reseller ${String(i + 4).padStart(2, "0")}`,
    erpCustomerId: String(10600 + i),
    orders30Days: 0,
  }));
}

const base = {
  status: "receiving",
  location: null,
  heldOrders: 0,
  pendingMove: null,
} as const;

export const subsidiaryFixtures: SubsidiaryRecord[] = [
  {
    ...base,
    id: "sub-netsuite-distribution",
    name: "NetSuite Distribution",
    displayId: "oc_1b7e40c2d913",
    connectionId: "ns-1234567",
    company: { kind: "list", companyId: "1" },
    country: "US",
    language: "en-US",
    timeZone: "America/New_York",
    resellers: [
      { resellerName: "Summit Retail Partners", erpCustomerId: "10422", orders30Days: 180 },
      { resellerName: "CDW", erpCustomerId: "10433", orders30Days: 75 },
    ],
  },
  {
    ...base,
    id: "sub-meridian",
    name: "Meridian Wholesale Group",
    displayId: "oc_f9d5c0211a49",
    connectionId: "ns-1234567",
    company: { kind: "list", companyId: "4" },
    country: "US",
    language: "en-US",
    timeZone: "America/Chicago",
    location: { id: "12", name: "Dallas DC" },
    heldOrders: 2,
    resellers: [
      { resellerName: "Summit Retail Partners", erpCustomerId: "10511", orders30Days: 214 },
      { resellerName: "CDW", erpCustomerId: "10587", orders30Days: 96 },
      { resellerName: "Contoso Retail", erpCustomerId: null, orders30Days: 0 },
      ...sampleResellers(43),
    ],
  },
  {
    ...base,
    id: "sub-cascade",
    name: "Cascade Trading Partners",
    displayId: "oc_7a20c95e1f04",
    connectionId: "ns-1234567",
    company: { kind: "list", companyId: "7" },
    country: "US",
    language: "en-US",
    timeZone: "America/Los_Angeles",
    resellers: [
      { resellerName: "Summit Retail Partners", erpCustomerId: "10530", orders30Days: 58 },
      { resellerName: "Contoso Retail", erpCustomerId: "10541", orders30Days: 12 },
    ],
  },
  {
    ...base,
    id: "sub-brightline",
    name: "Brightline Wholesale Co.",
    displayId: "oc_c3e8a1f07b52",
    connectionId: "ns-7654321",
    company: { kind: "list", companyId: "1" },
    country: "US",
    language: "en-US",
    timeZone: "America/New_York",
    resellers: [{ resellerName: "Summit Retail Partners", erpCustomerId: "2201", orders30Days: 40 }],
  },
  {
    ...base,
    id: "sub-northwind-eu",
    name: "Northwind EU",
    displayId: "oc_5d91b2e6a830",
    connectionId: "sap-eu",
    company: { kind: "sap", salesOrg: "1010", channel: "20", division: "00" },
    country: "DE",
    language: "de",
    timeZone: "Europe/Berlin",
    resellers: [{ resellerName: "CDW", erpCustomerId: "20017", orders30Days: 33 }],
  },
  {
    ...base,
    id: "sub-northwind-nordics",
    name: "Northwind Nordics",
    displayId: "oc_e04f6c8b2a17",
    connectionId: "sap-eu",
    company: { kind: "sap", salesOrg: "1020", channel: "10", division: "00" },
    country: "SE",
    language: "sv",
    timeZone: "Europe/Stockholm",
    resellers: [{ resellerName: "Litware", erpCustomerId: "30005", orders30Days: 21 }],
  },
  {
    ...base,
    id: "sub-northwind-us",
    name: "Northwind US",
    displayId: "oc_92ab7d14c6e0",
    connectionId: "sap-us",
    company: { kind: "sap", salesOrg: "1710", channel: null, division: null },
    country: "US",
    language: "en-US",
    timeZone: "America/New_York",
    resellers: [],
  },
  {
    ...base,
    id: "sub-northstar",
    name: "Northstar Distribution",
    displayId: "oc_4f3c0e9d7b28",
    connectionId: "northstar-odoo",
    company: { kind: "list", companyId: "1" },
    country: "US",
    language: "en-US",
    timeZone: "America/Chicago",
    resellers: [{ resellerName: "Summit Retail Partners", erpCustomerId: "1", orders30Days: 64 }],
  },
];
