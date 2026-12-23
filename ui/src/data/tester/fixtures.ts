/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import type { Id } from "../types";
import type {
  RequestOrigin,
  RequestPart,
  ResponseValue,
  SampleOrder,
  TesterConnection,
  TesterOperationSummary,
  UrlSegment,
} from "./types";

/*
 * Text may hold placeholders filled from the connection and the order:
 * {host}, {client}, {po}, {customer}, {erpOrderId}.
 */
export interface OperationTemplate extends TesterOperationSummary {
  url: UrlSegment[];
  signIn: string;
  partsTitle: string;
  parts: RequestPart[];
  headers: RequestPart[];
  response: ResponseValue[];
  understood: { label: string; value: string }[];
}

export interface TesterFixture {
  connections: (TesterConnection & { vars: Record<string, string> })[];
  orders: (SampleOrder & { vars: Record<string, string> })[];
  operations: OperationTemplate[];
  /** When the saved answers shown in "Preview only" were received. */
  savedAt: string;
}

const seg = (text: string, origin: RequestOrigin, from = ""): UrlSegment => ({ text, origin, from });
const part = (name: string, value: string | null, comesFrom: string): RequestPart => ({
  name,
  value,
  comesFrom,
});
const res = (key: string, value: string, usedFor: string | null = null): ResponseValue => ({
  key,
  value,
  usedFor,
});

// ---------- SAP S/4HANA ----------

const sapHost = seg("{host}", "connection", "Web address of this connection");
const sapSvc = seg("/sap/opu/odata/sap/API_SALES_ORDER_SRV", "setup", "SAP S/4HANA setup");
const sapClient = [
  seg("?", "setup", "SAP S/4HANA setup"),
  seg("sap-client={client}", "connection", "SAP client of this connection"),
];
const signInRead = "We sign in first with the app login of this connection. The token is reused until 11:40.";
const sapReadHeaders = [
  part("Authorization", null, "Sign-in of this connection"),
  part("Accept", "application/json", "SAP S/4HANA setup"),
];

const sapOperations: OperationTemplate[] = [
  {
    id: "find",
    method: "GET",
    name: "Look for the order",
    when: "Before sending, to avoid duplicates",
    writes: false,
    url: [
      sapHost,
      sapSvc,
      seg("/A_SalesOrder", "setup", "SAP S/4HANA setup"),
      seg("?$filter=PurchaseOrderByCustomer eq '", "setup", "SAP S/4HANA setup"),
      seg("{po}", "order", "Reseller PO number"),
      seg("' and SoldToParty eq '", "setup", "SAP S/4HANA setup"),
      seg("{customer}", "order", "Reseller customer number"),
      seg("'&sap-client={client}", "connection", "SAP client of this connection"),
    ],
    signIn: signInRead,
    partsTitle: "Search",
    parts: [
      part("PurchaseOrderByCustomer", "{po}", "The order"),
      part("SoldToParty", "{customer}", "The order"),
      part("$select", "SalesOrder", "SAP S/4HANA setup"),
    ],
    headers: sapReadHeaders,
    response: [res("d.results", "[ ] (none)", "No duplicate")],
    understood: [{ label: "Already in SAP?", value: "No, safe to send" }],
  },
  {
    id: "send",
    method: "POST",
    name: "Send the order",
    when: "Creates the sales order",
    writes: true,
    url: [sapHost, sapSvc, seg("/A_SalesOrder", "setup", "SAP S/4HANA setup"), ...sapClient],
    signIn: "We sign in, then fetch a CSRF token from SAP. Both happen on their own; you never set them up.",
    partsTitle: "Body (12 fields, first 3)",
    parts: [
      part("SalesOrganization", "1010", "Connection setting"),
      part("PurchaseOrderByCustomer", "{po}", "Order, last 20 characters"),
      part("YY1_EndCustomer_SDH", "Lakeside Medical Group", "Order · EU only"),
    ],
    headers: [
      part("Authorization", null, "Sign-in of this connection"),
      part("Accept", "application/json", "SAP S/4HANA setup"),
      part("Content-Type", "application/json", "SAP S/4HANA setup"),
      part("x-csrf-token", null, "Fetched from SAP before sending"),
    ],
    response: [
      res("d.SalesOrder", "{erpOrderId}", "SAP order number"),
      res("d.OverallSDProcessStatus", "A", "Order status"),
      res("d.TotalCreditCheckStatus", "A", "Order status"),
      res("d.SalesOrderType", "OR"),
    ],
    understood: [
      { label: "SAP order number", value: "{erpOrderId}" },
      { label: "Resellers see", value: "Sent to ERP" },
    ],
  },
  {
    id: "status",
    method: "GET",
    name: "Read the status",
    when: "Every 15 minutes until closed",
    writes: false,
    url: [
      sapHost,
      sapSvc,
      seg("/A_SalesOrder('", "setup", "SAP S/4HANA setup"),
      seg("{erpOrderId}", "order", "SAP order number saved when we sent it"),
      seg("')", "setup", "SAP S/4HANA setup"),
      ...sapClient,
    ],
    signIn: signInRead,
    partsTitle: "Query",
    parts: [
      part("$select", "SalesOrder, 4 status fields, DeliveryBlockReason", "Setup · EU adds the last one"),
      part("sap-client", "{client}", "Connection setting"),
      part("$format", "json", "SAP S/4HANA setup"),
    ],
    headers: sapReadHeaders,
    response: [
      res("d.SalesOrder", "{erpOrderId}", "SAP order number"),
      res("d.OverallSDProcessStatus", "A", "Order status"),
      res("d.OverallOrdReltdBillgStatus", "A", "Order status"),
      res("d.OverallSDDocumentRejectionSts", "", "Order status"),
      res("d.DeliveryBlockReason", "", "EU status rule"),
      res("d.NetAmount", "33725.00"),
    ],
    understood: [
      { label: "Rule that matched", value: "4: SAP accepted the order" },
      { label: "Resellers see", value: "Confirmed" },
    ],
  },
  {
    id: "deliveries",
    method: "GET",
    name: "Read deliveries",
    when: "After the order is confirmed",
    writes: false,
    url: [
      sapHost,
      seg("/sap/opu/odata/sap/API_OUTBOUND_DELIVERY_SRV/A_OutbDeliveryItem", "setup", "SAP S/4HANA setup"),
      seg("?$filter=ReferenceSDDocument eq '", "setup", "SAP S/4HANA setup"),
      seg("{erpOrderId}", "order", "SAP order number"),
      seg("'&sap-client={client}", "connection", "SAP client of this connection"),
    ],
    signIn: "We sign in first. Nothing else is needed for reading.",
    partsTitle: "Query",
    parts: [
      part("ReferenceSDDocument", "{erpOrderId}", "The order"),
      part("sap-client", "{client}", "Connection setting"),
      part("$format", "json", "SAP S/4HANA setup"),
    ],
    headers: sapReadHeaders,
    response: [
      res("DeliveryDocument", "80000456", "Shipment number"),
      res("Material", "TG12-DOCKU4", "Shipped product"),
      res("ActualDeliveryQuantity", "20", "Shipped quantity"),
      res("ShippingPoint", "1010"),
    ],
    understood: [
      { label: "Shipment 80000456", value: "25 laptops, 20 docks" },
      { label: "Resellers see", value: "5 docks still to come" },
    ],
  },
  {
    id: "invoices",
    method: "GET",
    name: "Read invoices",
    when: "After delivery",
    writes: false,
    url: [
      sapHost,
      seg("/sap/opu/odata/sap/API_BILLING_DOCUMENT_SRV/A_BillingDocumentItem", "setup", "SAP S/4HANA setup"),
      seg("?$filter=SalesDocument eq '", "setup", "SAP S/4HANA setup"),
      seg("{erpOrderId}", "order", "SAP order number"),
      seg("'&sap-client={client}", "connection", "SAP client of this connection"),
    ],
    signIn: "We sign in first. Nothing else is needed for reading.",
    partsTitle: "Query",
    parts: [
      part("SalesDocument", "{erpOrderId}", "The order"),
      part("sap-client", "{client}", "Connection setting"),
      part("$format", "json", "SAP S/4HANA setup"),
    ],
    headers: sapReadHeaders,
    response: [
      res("BillingDocument", "90004561", "Invoice number"),
      res("BillingQuantity", "25", "Invoiced quantity"),
    ],
    understood: [
      { label: "Invoice 90004561", value: "25 laptops" },
      { label: "Resellers see", value: "Invoiced in part" },
    ],
  },
];

// ---------- NetSuite ----------

const nsHost = seg("{host}", "connection", "Web address of this connection");
const nsHeaders = [
  part("Authorization", null, "Sign-in of this connection"),
  part("Accept", "application/json", "NetSuite setup"),
];

const netsuiteOperations: OperationTemplate[] = [
  {
    id: "find",
    method: "GET",
    name: "Look for the order",
    when: "Before sending, to avoid duplicates",
    writes: false,
    url: [
      nsHost,
      seg("/services/rest/record/v1/salesOrder", "setup", "NetSuite setup"),
      seg('?q=otherRefNum IS "', "setup", "NetSuite setup"),
      seg("{po}", "order", "Reseller PO number"),
      seg('"', "setup", "NetSuite setup"),
    ],
    signIn: "We sign in with the token of this connection. Nothing else is needed.",
    partsTitle: "Search",
    parts: [part("otherRefNum", "{po}", "The order")],
    headers: nsHeaders,
    response: [res("count", "0", "No duplicate")],
    understood: [{ label: "Already in NetSuite?", value: "No, safe to send" }],
  },
  {
    id: "send",
    method: "POST",
    name: "Send the order",
    when: "Creates the sales order",
    writes: true,
    url: [nsHost, seg("/services/rest/record/v1/salesOrder", "setup", "NetSuite setup")],
    signIn: "We sign in with the token of this connection. Nothing else is needed.",
    partsTitle: "Body (6 fields, first 2)",
    parts: [part("entity", "{customer}", "The order"), part("otherRefNum", "{po}", "The order")],
    headers: [...nsHeaders, part("Content-Type", "application/json", "NetSuite setup")],
    response: [res("id", "{erpOrderId}", "NetSuite order number")],
    understood: [
      { label: "NetSuite order number", value: "{erpOrderId}" },
      { label: "Resellers see", value: "Sent to ERP" },
    ],
  },
  {
    id: "status",
    method: "GET",
    name: "Read the status",
    when: "Every 15 minutes until closed",
    writes: false,
    url: [
      nsHost,
      seg("/services/rest/record/v1/salesOrder/", "setup", "NetSuite setup"),
      seg("{erpOrderId}", "order", "NetSuite order number saved when we sent it"),
    ],
    signIn: "We sign in with the token of this connection. Nothing else is needed.",
    partsTitle: "Query",
    parts: [part("fields", "status, tranId", "NetSuite setup")],
    headers: nsHeaders,
    response: [
      res("tranId", "SO-5521", "NetSuite order number"),
      res("status", "Pending Fulfillment", "Order status"),
    ],
    understood: [{ label: "Resellers see", value: "Confirmed" }],
  },
];

// ---------- Odoo ----------

const odooOperations: OperationTemplate[] = [
  {
    id: "send",
    method: "POST",
    name: "Send the order",
    when: "Creates the sales order",
    writes: true,
    url: [
      seg("{host}", "connection", "Web address of this connection"),
      seg("/jsonrpc", "setup", "Odoo setup"),
    ],
    signIn: "We sign in with the API key of this connection on every call.",
    partsTitle: "Body (5 fields, first 2)",
    parts: [part("partner_id", "{customer}", "The order"), part("client_order_ref", "{po}", "The order")],
    headers: [part("Content-Type", "application/json", "Odoo setup")],
    response: [res("result", "{erpOrderId}", "Odoo order number")],
    understood: [{ label: "Resellers see", value: "Sent to ERP" }],
  },
  {
    id: "status",
    method: "POST",
    name: "Read the status",
    when: "Every 15 minutes until closed",
    writes: false,
    url: [
      seg("{host}", "connection", "Web address of this connection"),
      seg("/jsonrpc", "setup", "Odoo setup"),
    ],
    signIn: "We sign in with the API key of this connection on every call.",
    partsTitle: "Body",
    parts: [part("model", "sale.order", "Odoo setup"), part("fields", "name, state", "Odoo setup")],
    headers: [part("Content-Type", "application/json", "Odoo setup")],
    response: [res("name", "S00042", "Odoo order number"), res("state", "sale", "Order status")],
    understood: [{ label: "Resellers see", value: "Confirmed" }],
  },
];

export const testerFixtures: Record<Id, TesterFixture> = {
  "sap-s4": {
    connections: [
      {
        id: "sap-eu",
        label: "Northwind SAP, EU",
        environment: "production",
        vars: { host: "https://my300456-api.s4hana.example.com", client: "100" },
      },
      {
        id: "sap-test",
        label: "SAP, test system",
        environment: "test",
        vars: { host: "https://my300456-test.s4hana.example.com", client: "200" },
      },
      {
        id: "sap-us",
        label: "SAP, US production",
        environment: "production",
        vars: { host: "https://my300789-api.s4hana.example.com", client: "100" },
      },
    ],
    orders: [
      {
        id: "cdw-po-10422",
        label: "CDW-PO-10422 · 2 lines · SAP 1000123",
        vars: { po: "CDW-PO-10422", customer: "10100007", erpOrderId: "1000123" },
      },
      {
        id: "made-up",
        label: "Sample order (made up)",
        vars: { po: "SAMPLE-PO-0001", customer: "10100099", erpOrderId: "1000999" },
      },
    ],
    operations: sapOperations,
    savedAt: "2025-03-04T10:52:00",
  },
  netsuite: {
    connections: [
      {
        id: "ns-1234567",
        label: "NetSuite 1234567",
        environment: "production",
        vars: { host: "https://1234567.suitetalk.api.netsuite.example.com" },
      },
      {
        id: "ns-7654321",
        label: "NetSuite 7654321",
        environment: "production",
        vars: { host: "https://7654321.suitetalk.api.netsuite.example.com" },
      },
      {
        id: "ns-sandbox",
        label: "NetSuite sandbox",
        environment: "test",
        vars: { host: "https://1234567-sb1.suitetalk.api.netsuite.example.com" },
      },
    ],
    orders: [
      {
        id: "cdw-po-10422",
        label: "CDW-PO-10422 · 2 lines · NetSuite 8841",
        vars: { po: "CDW-PO-10422", customer: "4410", erpOrderId: "8841" },
      },
    ],
    operations: netsuiteOperations,
    savedAt: "2025-11-28T09:15:00",
  },
  odoo: {
    connections: [
      {
        id: "northstar-odoo",
        label: "Northstar Odoo",
        environment: "production",
        vars: { host: "https://northstar.odoo.example.com" },
      },
    ],
    orders: [
      {
        id: "cdw-po-10422",
        label: "CDW-PO-10422 · 1 line · Odoo 42",
        vars: { po: "CDW-PO-10422", customer: "88", erpOrderId: "42" },
      },
    ],
    operations: odooOperations,
    savedAt: "2025-10-02T14:05:00",
  },
};
