/*
 * FICTIONAL SAMPLE DATA from the Admin console design (design/admin-console).
 * It exists only so the screens can be built before their APIs. Do not use it as seed
 * data, and do not treat any name, number or account here as real.
 */
import type { AssistantDraft, ConsoleCounts, CurrentUser, ErpTypeDetail, ErpTypeSummary } from "../types";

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

// Matches the `dynamics-365` row above: 3 of its 6 items need a check.
export const erpTypeAssistantDraft: AssistantDraft = {
  typeId: "dynamics-365",
  typeName: "Microsoft Dynamics 365",
  items: [
    {
      id: "signin",
      title: "How we sign in",
      summary:
        "An app login using a token from Microsoft. You give us an app ID; the secret goes into a secure vault.",
      needsCheck: false,
      source: "Sales order API guide, \u201cAuthentication\u201d section",
    },
    {
      id: "send",
      title: "How we send an order",
      summary:
        "We create a sales order. The reseller's customer number, their PO number and each product line go into the matching fields.",
      needsCheck: false,
      source: "Sales order API guide, \u201cCreate sales order\u201d section",
    },
    {
      id: "dupes",
      title: "How we avoid sending an order twice",
      summary: "Before sending, we look the order up by its reference.",
      needsCheck: true,
      question:
        'The guide shows two reference fields: "External document no." and "Your reference". The assistant picked "External document no." because the sample orders use it. Is that the field your team uses for reseller PO numbers?',
      source: "Sales order API guide, field reference table, cross-checked against the 3 sample orders",
    },
    {
      id: "updates",
      title: "How we check for updates",
      summary: "Every 30 minutes we read the order and its status until it is closed or cancelled.",
      needsCheck: false,
      source: "Sales order API guide, \u201cOrder status\u201d section",
    },
    {
      id: "status",
      title: "How their statuses translate to ours",
      summary: "Open \u2192 Confirmed, Shipped \u2192 Closed, Cancelled \u2192 Cancelled.",
      needsCheck: true,
      question:
        'The guide also lists "Released" and "Pending prepayment". The assistant isn\u2019t sure what resellers should see for these. It suggests Confirmed for both.',
      source: "Sales order API guide, status code appendix",
    },
    {
      id: "errors",
      title: "When to try again",
      summary:
        "Busy or unavailable errors are retried for up to 6 hours. Errors about wrong data stop and alert you.",
      needsCheck: true,
      question:
        "No examples of error messages were in the documents. The assistant used Microsoft's standard error codes. Add a sample error if you have one.",
      source:
        "Microsoft's standard Dynamics 365 error codes \u2014 no sample errors were in the documents shared",
    },
  ],
  documents: [
    { id: "guide", label: "Sales order API guide", kind: "pdf" },
    { id: "samples", label: "3 sample orders from their system", kind: "json" },
  ],
  credentialFields: [
    "Their system's web address",
    "An app login and its secret",
    "Company ID",
    "Warehouse location code",
  ],
};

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
