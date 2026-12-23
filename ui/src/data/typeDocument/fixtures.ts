/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import type { Id } from "../types";
import type { ConnectionSignIn } from "./checks";
import type { RichPart } from "./types";

/** Lines starting with "+" differ from the ERP type; the mark is not part of the file. */
function marked(lines: string[]): { text: string; changedLines: number[] } {
  return {
    text: lines.map((l) => (l.startsWith("+") ? ` ${l.slice(1)}` : l)).join("\n"),
    changedLines: lines.flatMap((l, i) => (l.startsWith("+") ? [i + 1] : [])),
  };
}

const sapV2 = [
  "{",
  '  "erp_type": "SAP_S4",',
  '  "version": 2,',
  '  "api_style": "SAP_ODATA_V2",',
  '  "auth": { "allowed_methods": ["BASIC", "OAUTH2_CLIENT_CREDENTIALS", "CLIENT_CERTIFICATE"], "default": "BASIC" },',
  '  "operations": {',
  '    "find_existing": {',
  '      "method": "GET",',
  '      "path": "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder",',
  "      \"query\": { \"$filter\": \"PurchaseOrderByCustomer eq '{client_reference}' and SoldToParty eq '{erp_customer_id}'\" },",
  '      "extract": { "erp_order_id": "$.SalesOrder" }',
  "    },",
  '    "submit": {',
  '      "method": "POST",',
  '      "path": "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder",',
  '      "body": {',
  '        "SalesOrderType": {',
  '          "when": [{ "if": { "all": [{ "field": "ship_to.country", "op": "in", "values": ["NO", "SE", "DK"] }] }, "value": "ZNO" }],',
  '          "else": { "from": "subsidiary.order_type" }',
  "        },",
  '        "SalesOrganization": { "from": "subsidiary.sales_org" },',
  '        "SoldToParty": { "from": "erp_customer_id" },',
  '        "PurchaseOrderByCustomer": { "from": "client_reference", "max_length": 35 },',
  '        "CustomerPurchaseOrderDate": { "from": "today", "format": "SAP_DATE" },',
  '        "to_Item": { "each": "lines", "map": {',
  '          "Material": { "from": "product_key", "lookup": "material_xref" },',
  '          "RequestedQuantity": { "from": "quantity", "format": "text" }',
  "        } }",
  "      },",
  '      "extract": { "erp_order_id": "$.d.SalesOrder" }',
  "    }",
  "  },",
  '  "status_rules": [',
  '    { "when": { "all": [{ "field": "rejection", "op": "in", "values": ["C"] }] }, "then": "CANCELLED" },',
  '    { "when": { "all": [{ "field": "billing", "op": "in", "values": ["C"] }] }, "then": "CLOSED" },',
  '    { "when": { "all": [',
  '        { "field": "process", "op": "in", "values": ["A", "B", "C"] },',
  '        { "any": [{ "field": "credit", "op": "empty" }, { "field": "credit", "op": "in", "values": ["A"] }] }',
  '    ] }, "then": "CONFIRMED" }',
  "  ],",
  '  "errors": { "transient": [429, 500, 502, 503, 504, "TIMEOUT"], "terminal": [400, 401, 404] }',
  "}",
];

/** v1: no order type by country, and the confirmed rule without the credit group. */
const ORDER_TYPE_LINES = { start: 16, end: 20 };
const confirmedRuleStart = sapV2.indexOf('    { "when": { "all": [');
const sapV1 = [
  ...sapV2.slice(0, ORDER_TYPE_LINES.start),
  ...sapV2.slice(ORDER_TYPE_LINES.end, confirmedRuleStart),
  '    { "when": { "all": [{ "field": "process", "op": "in", "values": ["A", "B", "C"] }] }, "then": "CONFIRMED" }',
  ...sapV2.slice(confirmedRuleStart + 4),
].map((l) => l.replace('"version": 2', '"version": 1'));

const sapEuMerged = marked([
  "{",
  '  "_comes_from": "SAP_S4 draft v2 + Northwind SAP, EU changes v1",',
  '  "connection": { "base_url": "https://my300456-api.s4hana.example.com", "auth": "OAUTH2_CLIENT_CREDENTIALS", "secret": "secret://erp/inst_eu01", "sap_client": "100", "timeout_seconds": 45 },',
  '  "operations": {',
  '    "submit": {',
  '      "body": {',
  '        "SalesOrderType": { "when": [ ... as in the ERP type ... ] },',
  '        "SalesOrganization": { "from": "subsidiary.sales_org" },',
  '+       "PurchaseOrderByCustomer": { "from": "client_reference", "calc": "$substring(client_reference, -20)" },',
  '+       "YY1_EndCustomer_SDH": { "from": "parties.end_customer_name", "max_length": 40 }',
  "      }",
  "    },",
  '    "fetch_status": {',
  '+     "extract": { "delivery_block": "$.d.DeliveryBlockReason" }',
  "    }",
  "  },",
  '  "status_rules": [',
  '+   { "when": { "any": [{ "field": "credit", "op": "in", "values": ["B"] }, { "field": "delivery_block", "op": "in", "values": ["01", "02"] }] }, "then": "NO_CHANGE", "_from": "Northwind SAP, EU" },',
  '    "... then the 3 ERP type rules ..."',
  "  ],",
  '  "subsidiaries": { "Northwind EU": { "sales_org": "1010", "dist_channel": "20" }, "Northwind Nordics": { "sales_org": "1020", "dist_channel": "10" } }',
  "}",
]);

const netsuiteV3 = [
  "{",
  '  "erp_type": "NETSUITE",',
  '  "version": 3,',
  '  "api_style": "NETSUITE_REST",',
  '  "auth": { "allowed_methods": ["TOKEN_BASED_AUTH", "OAUTH2_CLIENT_CREDENTIALS"], "default": "TOKEN_BASED_AUTH" },',
  '  "operations": {',
  '    "submit": {',
  '      "method": "POST",',
  '      "path": "/services/rest/record/v1/salesOrder",',
  '      "body": {',
  '        "entity": { "from": "erp_customer_id" },',
  '        "otherRefNum": { "from": "client_reference" },',
  '        "item": { "each": "lines", "map": { "item": { "from": "product_key", "lookup": "item_xref" } } }',
  "      },",
  '      "extract": { "erp_order_id": "$.id" }',
  "    }",
  "  },",
  '  "status_rules": [',
  '    { "when": { "all": [{ "field": "status", "op": "in", "values": ["Credit Hold"] }] }, "then": "NO_CHANGE" },',
  '    { "when": { "all": [{ "field": "status", "op": "in", "values": ["Pending Fulfillment"] }] }, "then": "CONFIRMED" },',
  '    { "when": { "all": [{ "field": "status", "op": "in", "values": ["Billed", "Closed"] }] }, "then": "CLOSED" }',
  "  ],",
  '  "errors": { "transient": [429, 500, 503, "TIMEOUT"], "terminal": [400, 401, 404] }',
  "}",
];

const odooV1 = [
  "{",
  '  "erp_type": "ODOO",',
  '  "version": 1,',
  '  "api_style": "ODOO_JSON_RPC",',
  '  "auth": { "allowed_methods": ["API_KEY"], "default": "API_KEY" },',
  '  "operations": {',
  '    "submit": {',
  '      "method": "POST",',
  '      "path": "/jsonrpc",',
  '      "body": { "model": "sale.order", "partner_id": { "from": "erp_customer_id" }, "client_order_ref": { "from": "client_reference" } },',
  '      "extract": { "erp_order_id": "$.result" }',
  "    }",
  "  },",
  '  "status_rules": [',
  '    { "when": { "all": [{ "field": "state", "op": "in", "values": ["sale"] }] }, "then": "CONFIRMED" },',
  '    { "when": { "all": [{ "field": "state", "op": "in", "values": ["done"] }] }, "then": "CLOSED" },',
  '    { "when": { "all": [{ "field": "state", "op": "in", "values": ["cancel"] }] }, "then": "CANCELLED" }',
  "  ],",
  '  "errors": { "transient": [429, 500, 503, "TIMEOUT"], "terminal": [400, 401, 404] }',
  "}",
];

/** A change the stand-in assistant knows how to make, found by words in the request. */
export interface CannedProposal {
  matches: RegExp;
  /** The line it replaces, and its replacement. */
  find: string;
  replace: string;
  explanation: RichPart[];
  /** Checks beyond the computed ones, for example examples the assistant added. */
  extraChecks: string[];
  /** For "Changed in draft", once applied. */
  summary: string;
}

export interface TypeDocumentFixture {
  /** The file of each version. */
  versions: Record<number, string>;
  /** "Changed in vN", per version. */
  changes: Record<number, string[]>;
  /** What one connection runs, per version. */
  merged: Record<number, { connection: { id: Id; name: string }; text: string; changedLines: number[] }>;
  signIns: ConnectionSignIn[];
  proposals: CannedProposal[];
}

const text = (lines: string[]) => lines.join("\n");

export const typeDocumentFixtures: Record<Id, TypeDocumentFixture> = {
  "sap-s4": {
    versions: { 1: text(sapV1), 2: text(sapV2) },
    changes: {
      1: ["First version"],
      2: ["Order type chosen by ship-to country", 'Status rule 4 now uses a nested "any of" group'],
    },
    merged: { 2: { connection: { id: "sap-eu", name: "Northwind SAP, EU" }, ...sapEuMerged } },
    signIns: [
      { name: "Northwind SAP, EU", method: "OAUTH2_CLIENT_CREDENTIALS" },
      { name: "Northwind SAP, US", method: "BASIC" },
    ],
    proposals: [
      {
        matches: /po date/i,
        find: '        "CustomerPurchaseOrderDate": { "from": "today", "format": "SAP_DATE" },',
        replace:
          '        "CustomerPurchaseOrderDate": { "from": "po_date", "default_from": "today", "format": "SAP_DATE" },',
        explanation: [
          { kind: "text", text: "I'll fill " },
          { kind: "code", text: "CustomerPurchaseOrderDate" },
          {
            kind: "text",
            text: " from the PO date on the reseller's order. If an order has no PO date, I'll keep today's date, so nothing breaks. This applies to ",
          },
          { kind: "strong", text: "all SAP connections" },
          { kind: "text", text: "." },
        ],
        extraChecks: ["2 new examples added: with and without a PO date"],
        summary: "PO date sent as CustomerPurchaseOrderDate, today's date if missing",
      },
    ],
  },
  netsuite: {
    versions: { 3: text(netsuiteV3) },
    changes: { 3: ["Credit hold mapped to On hold"] },
    merged: {},
    signIns: [
      { name: "NetSuite 1234567", method: "TOKEN_BASED_AUTH" },
      { name: "NetSuite 7654321", method: "TOKEN_BASED_AUTH" },
      { name: "NetSuite sandbox", method: "OAUTH2_CLIENT_CREDENTIALS" },
    ],
    proposals: [],
  },
  odoo: {
    versions: { 1: text(odooV1) },
    changes: { 1: ["First version"] },
    merged: {},
    signIns: [{ name: "Northstar Odoo", method: "API_KEY" }],
    proposals: [],
  },
};
