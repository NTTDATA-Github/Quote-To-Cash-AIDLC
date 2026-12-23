/*
 * FICTIONAL SAMPLE DATA from the Admin console design (design/admin-console).
 * It exists only so the screens can be built before their APIs. Do not use it as seed
 * data, and do not treat any name, number or account here as real.
 */
import type { ConsoleCounts, CurrentUser, ErpTypeDetail, ErpTypeSummary } from "../types";

export const currentUser: CurrentUser = {
  name: "Sample Operator",
  initials: "AR",
  roles: ["ADMIN"],
};

export const consoleCounts: ConsoleCounts = { openConflicts: 135 };

export const erpTypes: ErpTypeSummary[] = [
  {
    id: "sap-s4",
    name: "SAP S/4HANA",
    live: { version: 1, since: "2025-03-04" },
    waiting: { kind: "draft", version: 2 },
    connectionCount: 2,
  },
  {
    id: "netsuite",
    name: "NetSuite",
    live: { version: 3, since: "2025-11-28" },
    waiting: null,
    connectionCount: 3,
  },
  {
    id: "odoo",
    name: "Odoo",
    live: { version: 1, since: "2025-10-02" },
    waiting: null,
    connectionCount: 1,
  },
  {
    id: "dynamics-365",
    name: "Microsoft Dynamics 365",
    live: null,
    waiting: { kind: "assistant_draft", toCheck: 3 },
    connectionCount: 0,
  },
];

export const erpTypeDetails: Record<string, ErpTypeDetail> = {
  "sap-s4": {
    id: "sap-s4",
    name: "SAP S/4HANA",
    shortName: "SAP",
    versions: [
      {
        version: 2,
        state: "in_review",
        summary: "PO numbers cut to 20 characters for EU; on-hold status rule",
        tests: { passed: 14, total: 14 },
      },
      { version: 1, state: "live", summary: "First version", liveSince: "2025-03-04", approvedBy: "Ravi M." },
    ],
    connections: [
      { id: "sap-eu", name: "Northwind SAP, EU", typeVersion: 1, ownChanges: 3, health: "working" },
      { id: "sap-us", name: "Northwind SAP, US", typeVersion: 1, ownChanges: 0, health: "cant_sign_in" },
    ],
  },
  netsuite: {
    id: "netsuite",
    name: "NetSuite",
    shortName: "NetSuite",
    versions: [
      {
        version: 3,
        state: "live",
        summary: "Credit hold mapped to On hold",
        liveSince: "2025-11-28",
        approvedBy: "Ravi M.",
      },
    ],
    connections: [
      { id: "ns-1234567", name: "NetSuite 1234567", typeVersion: 3, ownChanges: 0, health: "working" },
      { id: "ns-7654321", name: "NetSuite 7654321", typeVersion: 3, ownChanges: 0, health: "working" },
      { id: "ns-sandbox", name: "NetSuite sandbox", typeVersion: 3, ownChanges: 0, health: "not_live" },
    ],
  },
  odoo: {
    id: "odoo",
    name: "Odoo",
    shortName: "Odoo",
    versions: [
      { version: 1, state: "live", summary: "First version", liveSince: "2025-10-02", approvedBy: "Ravi M." },
    ],
    connections: [
      { id: "northstar-odoo", name: "Northstar Odoo", typeVersion: 1, ownChanges: 0, health: "working" },
    ],
  },
};
