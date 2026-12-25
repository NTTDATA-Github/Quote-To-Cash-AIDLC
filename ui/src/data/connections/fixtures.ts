/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import { erpTypeDetails, erpTypes } from "@/data/fixtures/erpTypes";
import type { Id } from "@/data/types";
import type { ConnectionCheck, ConnectionDetail, StatusPolling, WizardErpType } from "./types";

const loadedAt = Date.now();
const minutesAgo = (m: number) => new Date(loadedAt - m * 60_000).toISOString();

const standardPolling: StatusPolling = {
  openOrders: 0,
  batchSize: 50,
  everyMinutes: 15,
  olderThanDays: 14,
  olderEveryHours: 2,
};

function workingChecks(): ConnectionCheck[] {
  return [
    { kind: "sign_in", outcome: "passed", at: minutesAgo(4) },
    { kind: "reachable", outcome: "passed", at: minutesAgo(4), answerMs: 310 },
    { kind: "sending", outcome: "passed", at: minutesAgo(10) },
    { kind: "reading", outcome: "passed", at: minutesAgo(4) },
  ];
}

export const connectionFixtures: ConnectionDetail[] = [
  {
    id: "sap-eu",
    name: "Northwind SAP, EU",
    typeId: "sap-s4",
    typeName: "SAP S/4HANA",
    typeShortName: "SAP",
    typeVersion: 1,
    environment: "production",
    live: true,
    paused: false,
    health: "working",
    since: "2025-03-04T09:00:00Z",
    address: "my300456-api.s4hana.example.com",
    sapClient: "100",
    timeoutSeconds: 45,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-eu-client",
      secret: {
        savedAt: "2025-12-02T10:00:00Z",
        savedBy: "a.rao",
        savedByYou: false,
        last4: "a91f",
        expiresOn: null,
      },
    },
    checks: workingChecks(),
    checksRunAt: minutesAgo(4),
    ownChanges: [
      {
        id: "change-end-customer",
        kind: "field_mapping",
        description: "Send the end customer in YY1_EndCustomer_SDH",
        state: "live",
        addedAt: "2025-03-04T09:00:00Z",
        addedBy: "a.rao",
      },
      {
        id: "change-po-last-20",
        kind: "field_mapping",
        description: "Keep the last 20 characters of the PO number",
        state: "waiting_for_approval",
        addedAt: "2025-12-01T09:00:00Z",
        addedBy: "a.rao",
      },
      {
        id: "change-delivery-block",
        kind: "status_rule",
        description: 'Delivery block 01 or 02 means "No change"',
        state: "live",
        addedAt: "2025-06-12T09:00:00Z",
        addedBy: "a.rao",
      },
    ],
    subsidiaries: [
      {
        id: "sub-northwind-eu",
        name: "Northwind EU",
        erpCompany: { kind: "sap_sales_area", salesOrg: "1010", channel: "20", division: "00" },
      },
      {
        id: "sub-northwind-nordics",
        name: "Northwind Nordics",
        erpCompany: { kind: "sap_sales_area", salesOrg: "1020", channel: "10", division: "00" },
      },
    ],
    requestLimit: { maxConcurrent: 6, inUse: 2 },
    polling: { ...standardPolling, openOrders: 186 },
  },
  {
    id: "sap-us",
    name: "Northwind SAP, US",
    typeId: "sap-s4",
    typeName: "SAP S/4HANA",
    typeShortName: "SAP",
    typeVersion: 1,
    environment: "production",
    live: true,
    paused: false,
    health: "cant_sign_in",
    since: "2025-05-19T09:00:00Z",
    address: "my300789-api.s4hana.example.com",
    sapClient: "100",
    timeoutSeconds: 45,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-us-client",
      secret: {
        savedAt: "2025-05-19T09:00:00Z",
        savedBy: "a.rao",
        savedByYou: false,
        last4: "07c2",
        expiresOn: null,
      },
    },
    checks: [
      {
        kind: "sign_in",
        outcome: "failed",
        at: minutesAgo(12),
        note: "SAP refused the login. The secret may have changed.",
      },
      { kind: "reachable", outcome: "passed", at: minutesAgo(12), answerMs: 420 },
      { kind: "sending", outcome: "not_run", at: minutesAgo(190), note: "Waiting for sign-in" },
      { kind: "reading", outcome: "not_run", at: minutesAgo(190), note: "Waiting for sign-in" },
    ],
    checksRunAt: minutesAgo(12),
    ownChanges: [],
    subsidiaries: [
      {
        id: "sub-northwind-us",
        name: "Northwind US",
        erpCompany: { kind: "sap_sales_area", salesOrg: "1710", channel: "10", division: "00" },
      },
    ],
    requestLimit: { maxConcurrent: 4, inUse: 0 },
    polling: { ...standardPolling, openOrders: 42 },
  },
  {
    id: "ns-1234567",
    name: "NetSuite 1234567",
    typeId: "netsuite",
    typeName: "NetSuite",
    typeShortName: "NetSuite",
    typeVersion: 3,
    environment: "production",
    live: true,
    paused: false,
    health: "working",
    since: "2024-11-08T09:00:00Z",
    address: "1234567.suitetalk.api.example.com",
    sapClient: null,
    timeoutSeconds: 30,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-ns-main",
      secret: {
        savedAt: "2025-09-14T09:00:00Z",
        savedBy: "j.okafor",
        savedByYou: false,
        last4: "5d0e",
        expiresOn: null,
      },
    },
    checks: workingChecks(),
    checksRunAt: minutesAgo(4),
    ownChanges: [],
    subsidiaries: [
      {
        id: "sub-netsuite-distribution",
        name: "NetSuite Distribution",
        erpCompany: { kind: "netsuite_subsidiary", subsidiaryId: "1" },
      },
      {
        id: "sub-meridian",
        name: "Meridian Wholesale Group",
        erpCompany: { kind: "netsuite_subsidiary", subsidiaryId: "4" },
      },
      {
        id: "sub-cascade",
        name: "Cascade Trading Partners",
        erpCompany: { kind: "netsuite_subsidiary", subsidiaryId: "7" },
      },
    ],
    requestLimit: { maxConcurrent: 5, inUse: 1 },
    polling: { ...standardPolling, openOrders: 97 },
  },
  {
    id: "ns-7654321",
    name: "NetSuite 7654321",
    typeId: "netsuite",
    typeName: "NetSuite",
    typeShortName: "NetSuite",
    typeVersion: 3,
    environment: "production",
    live: true,
    paused: false,
    health: "working",
    since: "2025-02-10T09:00:00Z",
    address: "7654321.suitetalk.api.example.com",
    sapClient: null,
    timeoutSeconds: 30,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-ns-brightline",
      secret: {
        savedAt: "2025-10-03T09:00:00Z",
        savedBy: "j.okafor",
        savedByYou: false,
        last4: "e3b8",
        expiresOn: null,
      },
    },
    checks: workingChecks(),
    checksRunAt: minutesAgo(4),
    ownChanges: [],
    subsidiaries: [
      {
        id: "sub-brightline",
        name: "Brightline Wholesale Co.",
        erpCompany: { kind: "netsuite_subsidiary", subsidiaryId: "1" },
      },
    ],
    requestLimit: { maxConcurrent: 5, inUse: 0 },
    polling: { ...standardPolling, openOrders: 23 },
  },
  {
    id: "ns-sandbox",
    name: "NetSuite sandbox",
    typeId: "netsuite",
    typeName: "NetSuite",
    typeShortName: "NetSuite",
    typeVersion: 3,
    environment: "sandbox",
    live: false,
    paused: false,
    health: "not_live",
    since: null,
    address: "1234567-sb1.suitetalk.api.example.com",
    sapClient: null,
    timeoutSeconds: 30,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-ns-sandbox",
      secret: null,
    },
    checks: [
      { kind: "sign_in", outcome: "not_run", at: null, note: "No secret saved yet" },
      { kind: "reachable", outcome: "passed", at: minutesAgo(30), answerMs: 520 },
      { kind: "sending", outcome: "not_run", at: null, note: "Starts when it goes live" },
      { kind: "reading", outcome: "not_run", at: null, note: "Starts when it goes live" },
    ],
    checksRunAt: minutesAgo(30),
    ownChanges: [],
    subsidiaries: [],
    requestLimit: { maxConcurrent: 2, inUse: 0 },
    polling: standardPolling,
  },
  {
    id: "northstar-odoo",
    name: "Northstar Odoo",
    typeId: "odoo",
    typeName: "Odoo",
    typeShortName: "Odoo",
    typeVersion: 1,
    environment: "production",
    live: true,
    paused: false,
    health: "working",
    since: "2025-07-21T09:00:00Z",
    address: "northstar.odoo.example.com",
    sapClient: null,
    timeoutSeconds: 30,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: "portal-integration",
      secret: {
        savedAt: "2025-07-21T09:00:00Z",
        savedBy: "m.lind",
        savedByYou: false,
        last4: "9a2c",
        expiresOn: null,
      },
    },
    checks: workingChecks(),
    checksRunAt: minutesAgo(4),
    ownChanges: [],
    subsidiaries: [
      {
        id: "sub-northstar",
        name: "Northstar Distribution",
        erpCompany: { kind: "odoo_company", companyId: "1" },
      },
    ],
    requestLimit: { maxConcurrent: 3, inUse: 0 },
    polling: { ...standardPolling, openOrders: 11 },
  },
];

/** Connections whose saved secret the ERP currently refuses. */
export const rejectedSecretFixtures: string[] = ["sap-us"];

/**
 * A wizard-only preview of each live ERP type's field mapping (FE-04): display extras the
 * real "Setup → ERP types" list has no equivalent for. Every *identity* field (id, name,
 * shortName, which types are "Ready to connect") comes from the one real list below
 * instead — this used to be a second, separately hand-maintained list that simply forgot
 * to include Odoo.
 */
const WIZARD_MAPPING_PREVIEW: Record<Id, WizardErpType["mappingPreview"]> = {
  "sap-s4": [
    { erpField: "Customer PO number", filledWith: "Reseller's PO number", source: "standard" },
    { erpField: "Sales organization", filledWith: "From the subsidiary's sales area", source: "standard" },
    { erpField: "Order reference", filledWith: "Last 20 characters of PO number", source: "changed" },
  ],
  netsuite: [
    { erpField: "PO number", filledWith: "Reseller's PO number", source: "standard" },
    { erpField: "Subsidiary", filledWith: "From the subsidiary's NetSuite ID", source: "standard" },
    { erpField: "Memo", filledWith: "Last 20 characters of PO number", source: "changed" },
  ],
  // Same fields the Field Mapping page already shows for Odoo (data/mapping/fixtures.ts).
  odoo: [
    { erpField: "partner_id", filledWith: "Reseller's customer number", source: "standard" },
    { erpField: "client_order_ref", filledWith: "Reseller's PO number", source: "standard" },
  ],
};

const WIZARD_STANDARD_FIELD_COUNT: Record<Id, number> = { "sap-s4": 46, netsuite: 31, odoo: 22 };

/** Step 1's own "ERP type" option list, driven by the same live ERP types Setup → ERP
 * types shows (FE-04) — every live type gets a wizard entry, so a new live type never
 * needs a separate update here to appear in the wizard. */
export const wizardErpTypeFixtures: WizardErpType[] = erpTypes
  .filter((t) => t.live !== null)
  .map((t) => ({
    id: t.id,
    name: t.name,
    shortName: erpTypeDetails[t.id]?.shortName ?? t.name,
    standardFieldCount: WIZARD_STANDARD_FIELD_COUNT[t.id] ?? 0,
    mappingPreview: WIZARD_MAPPING_PREVIEW[t.id] ?? [],
  }));

/** Sales organizations that exist in the fictional SAP systems, checked in step 4. */
export const knownSalesOrgFixtures: string[] = ["1010", "1020", "1710", "2010"];

/** The sample order walked through the dry run. */
export const dryRunOrderFixture = {
  customerNumber: "10100007",
  poNumber: "CDW-PO-10422",
  lines: [
    { code: "TG11", quantity: 25 },
    { code: "TG12", quantity: 25 },
  ],
};

export const currentOperatorName = "Sample Operator";
