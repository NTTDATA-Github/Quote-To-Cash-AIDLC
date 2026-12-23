/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import type { Id } from "@/data/types";
import type { BuysFrom, Endpoint, OrderChannels, Quote, ResellerStatus, UpdateType } from "./types";

/** A reseller as the fixture store keeps it. Problems and counts are derived. */
export interface ResellerRecord {
  id: Id;
  name: string;
  contactEmail: string;
  status: ResellerStatus;
  buysFrom: BuysFrom[];
  endpoints: Endpoint[];
  signingSecretEnding: string;
  quotes: Quote[];
  updateTypes: UpdateType[];
  channels: OrderChannels;
}

const ALL_UPDATES: UpdateType[] = ["confirmed", "shipped", "invoiced", "cancelled", "needs_correction"];

// Times have no offset, so they show as written in any time zone.
export const resellerFixtures: ResellerRecord[] = [
  {
    id: "tnt_demo",
    name: "Summit Retail Partners",
    contactEmail: "orders@summit.example",
    status: "active",
    buysFrom: [
      {
        subsidiaryId: "sub-northstar",
        subsidiaryName: "Northstar Distribution",
        connectionId: "northstar-odoo",
        connectionName: "Northstar Odoo",
        erpCustomerId: "1",
      },
      {
        subsidiaryId: "sub-netsuite-distribution",
        subsidiaryName: "NetSuite Distribution",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10422",
      },
      {
        subsidiaryId: "sub-meridian",
        subsidiaryName: "Meridian Wholesale Group",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10511",
      },
      {
        subsidiaryId: "sub-cascade",
        subsidiaryName: "Cascade Trading Partners",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10530",
      },
      {
        subsidiaryId: "sub-brightline",
        subsidiaryName: "Brightline Wholesale Co.",
        connectionId: "ns-7654321",
        connectionName: "NetSuite 7654321",
        erpCustomerId: "2201",
      },
    ],
    endpoints: [
      {
        id: "ep-summit-staging",
        url: "https://o2c-staging-mock-reseller.example/hooks",
        state: { kind: "delivering", deliveredPercent7Days: 99.8, lastUpdateAt: "2026-12-05T14:59:00" },
      },
      {
        id: "ep-summit-tech",
        url: "https://tech-solutions.example/hooks",
        state: {
          kind: "failing",
          since: "2026-12-05T14:52:00",
          answer: 503,
          queued: 23,
          retryEveryMinutes: 10,
          nextRetryAt: "2026-12-05T15:10:00",
        },
      },
    ],
    signingSecretEnding: "7c2a",
    quotes: [
      {
        id: "qot_5439f4160cdb",
        subsidiaryId: "sub-netsuite-distribution",
        subsidiaryName: "NetSuite Distribution",
        product: "ANVIL",
        unitPrice: 19.99,
        currency: "USD",
        validUntil: "2026-12-31",
        status: "issued",
      },
      {
        id: "qot_a37dc541121b",
        subsidiaryId: "sub-netsuite-distribution",
        subsidiaryName: "NetSuite Distribution",
        product: "ANVIL",
        unitPrice: 19.99,
        currency: "USD",
        validUntil: "2026-12-31",
        status: "accepted",
      },
      {
        id: "qot_bb2f82960816",
        subsidiaryId: "sub-meridian",
        subsidiaryName: "Meridian Wholesale Group",
        product: "NW-LAP-14",
        unitPrice: 1180,
        currency: "USD",
        validUntil: "2027-01-15",
        status: "accepted",
      },
    ],
    updateTypes: ALL_UPDATES,
    channels: {
      api: { clientId: "tnt_demo", keyEnding: "91fa" },
      files: "Excel, Summit format v2",
      autoCreate: { on: true, afterCleanOrders: 10 },
    },
  },
  {
    id: "tnt_cdw",
    name: "CDW",
    contactEmail: "edi@cdw.example",
    status: "active",
    buysFrom: [
      {
        subsidiaryId: "sub-netsuite-distribution",
        subsidiaryName: "NetSuite Distribution",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10433",
      },
      {
        subsidiaryId: "sub-meridian",
        subsidiaryName: "Meridian Wholesale Group",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10587",
      },
      {
        subsidiaryId: "sub-northwind-eu",
        subsidiaryName: "Northwind EU",
        connectionId: "sap-eu",
        connectionName: "Northwind SAP, EU",
        erpCustomerId: "20017",
      },
    ],
    endpoints: [
      {
        id: "ep-cdw-orders",
        url: "https://hooks.cdw.example/orders",
        state: { kind: "delivering", deliveredPercent7Days: 100, lastUpdateAt: "2026-12-05T14:41:00" },
      },
    ],
    signingSecretEnding: "b19e",
    quotes: [],
    updateTypes: ["confirmed", "shipped", "invoiced", "cancelled"],
    channels: {
      api: { clientId: "tnt_cdw", keyEnding: "3e0b" },
      files: null,
      autoCreate: { on: true, afterCleanOrders: 10 },
    },
  },
  {
    id: "tnt_contoso",
    name: "Contoso Retail",
    contactEmail: "purchasing@contoso.example",
    status: "active",
    buysFrom: [
      {
        subsidiaryId: "sub-meridian",
        subsidiaryName: "Meridian Wholesale Group",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: null,
      },
      {
        subsidiaryId: "sub-cascade",
        subsidiaryName: "Cascade Trading Partners",
        connectionId: "ns-1234567",
        connectionName: "NetSuite 1234567",
        erpCustomerId: "10541",
      },
    ],
    endpoints: [],
    signingSecretEnding: "40d8",
    quotes: [],
    updateTypes: ["confirmed", "shipped"],
    channels: {
      api: { clientId: "tnt_contoso", keyEnding: "5d21" },
      files: null,
      autoCreate: { on: false, afterCleanOrders: 10 },
    },
  },
  {
    id: "tnt_litware",
    name: "Litware",
    contactEmail: "ops@litware.example",
    status: "active",
    buysFrom: [
      {
        subsidiaryId: "sub-northwind-nordics",
        subsidiaryName: "Northwind Nordics",
        connectionId: "sap-eu",
        connectionName: "Northwind SAP, EU",
        erpCustomerId: "30005",
      },
    ],
    endpoints: [
      {
        id: "ep-litware",
        url: "https://litware.example/webhooks/o2c",
        state: { kind: "delivering", deliveredPercent7Days: 98.9, lastUpdateAt: "2026-12-05T13:20:00" },
      },
    ],
    signingSecretEnding: "e6f3",
    quotes: [],
    updateTypes: ALL_UPDATES,
    channels: { api: null, files: "CSV, Litware format v1", autoCreate: { on: false, afterCleanOrders: 10 } },
  },
];
