/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import { FIXTURE_NOW, fixtureOrderId } from "../orders/fixtures";
import type { ConflictChoice, ConflictGroup, ConflictOrderRef, ConnectionIncident } from "./types";

const HOUR = 3_600_000;

function due(hoursFromNow: number): string {
  return new Date(new Date(FIXTURE_NOW).getTime() + hoursFromNow * HOUR).toISOString();
}

function refs(numbers: string[], resellerName: string): ConflictOrderRef[] {
  return numbers.map((number) => ({ orderId: fixtureOrderId(number), number, resellerName }));
}

/** One fictional conflict id per order in the group, `orderCount` of them. */
function conflictIds(groupId: string, orderCount: number): string[] {
  return Array.from({ length: orderCount }, (_, i) => `${groupId}-cnf-${String(i + 1)}`);
}

function choices(
  groupId: string,
  list: [string, string, string, ConflictChoice["kind"]][],
): ConflictChoice[] {
  return list.map(([label, effect, action, kind], i) => ({
    id: `${groupId}-choice-${String(i + 1)}`,
    label,
    effect,
    action,
    kind,
  }));
}

const NETSUITE_DIST = { id: "sub-netsuite-distribution", name: "NetSuite Distribution" };
const NETSUITE = { id: "ns-1234567", name: "NetSuite 1234567" };
const SUMMIT = "Summit Retail Partners";

export function buildConflictFixtures(): ConflictGroup[] {
  return [
    {
      id: "odoo",
      title: "Odoo did not respond",
      type: "erp_unreachable",
      subsidiary: { id: "sub-northstar", name: "Northstar Distribution" },
      connection: { id: "northstar-odoo", name: "Northstar Odoo" },
      orderCount: 1,
      conflictIds: conflictIds("odoo", 1),
      severity: "medium",
      dueAt: due(-9 * 24),
      owner: "operator1",
      explanation:
        "This order waited because Odoo did not answer. Odoo has been answering again since yesterday, so a retry should work.",
      erpSaid: "target ERP connection unavailable",
      quote: null,
      aiHint: null,
      orders: refs(["PO-ui-demo-odoo-001"], "CDW"),
      choices: choices("odoo", [
        ["Retry now", "Odoo answered our last check 10 minutes ago.", "Retry 1 order", "resolve"],
        [
          "Cancel the order",
          "The reseller is told the supplier could not accept it. This can't be undone.",
          "Cancel 1 order",
          "resolve",
        ],
      ]),
      state: "open",
      outcome: null,
    },
    {
      id: "hold",
      title: "Customer on credit hold",
      type: "customer_on_hold",
      subsidiary: NETSUITE_DIST,
      connection: NETSUITE,
      orderCount: 2,
      conflictIds: conflictIds("hold", 2),
      severity: "high",
      dueAt: due(-2 * 24),
      owner: null,
      explanation:
        "NetSuite refused both orders because Summit Retail Partners is on credit hold in NetSuite. Retrying won't help until the hold is lifted.",
      erpSaid: "You cannot save this transaction because the customer is on credit hold.",
      quote: null,
      aiHint:
        "Summit Retail Partners has 2 invoices more than 60 days old in NetSuite, so the hold is probably about overdue payment.",
      orders: refs(["PO-48202-145537", "PO-48202-145723"], SUMMIT),
      choices: choices("hold", [
        [
          "Keep waiting, send when the hold is lifted",
          'We check every hour and send both orders on their own once NetSuite accepts them. The reseller sees "On hold at supplier".',
          "Keep waiting",
          "wait",
        ],
        ["Retry now", "Only if you know the hold was lifted.", "Retry 2 orders", "resolve"],
        [
          "Cancel both orders",
          "The reseller is told the supplier could not accept them. This can't be undone.",
          "Cancel 2 orders",
          "resolve",
        ],
      ]),
      state: "open",
      outcome: null,
    },
    {
      id: "price",
      title: "Price differs for ANVIL",
      type: "price_mismatch",
      subsidiary: NETSUITE_DIST,
      connection: NETSUITE,
      orderCount: 2,
      conflictIds: conflictIds("price", 2),
      severity: "high",
      dueAt: due(5),
      owner: null,
      explanation:
        "The reseller ordered ANVIL at 19.99. NetSuite's price is 24.99, which is 25% higher; the limit is 2%.",
      erpSaid: "Unit price · ANVIL (reseller 19.99, ERP 24.99)",
      quote: {
        id: "qot_5439f4160cdb",
        text: "ANVIL at 19.99 USD · issued 1 Dec · valid until 31 Dec 2026 · status Issued",
        resellerId: "tnt_demo",
      },
      aiHint:
        "NetSuite's price for ANVIL changed on 5 Dec. The reseller's quote is from 1 Dec, so they probably ordered from an old quote.",
      orders: refs(["PO-48203-145537", "PO-48203-145723"], SUMMIT),
      choices: choices("price", [
        [
          "Use the ERP price, 24.99",
          "We resend at 24.99 and tell the reseller the price changed.",
          "Resend at 24.99",
          "resolve",
        ],
        [
          "Honour the quote, 19.99",
          "The quote is still valid, so we send 19.99 as a price override. An Admin has to approve it.",
          "Ask for approval",
          "approval",
        ],
        [
          "Reject the orders",
          "The reseller is told the quoted price is no longer valid.",
          "Reject 2 orders",
          "resolve",
        ],
      ]),
      state: "open",
      outcome: null,
    },
    {
      id: "sku",
      title: "Product not in NetSuite: DOES-NOT-EXIST-SKU",
      type: "product_not_found",
      subsidiary: NETSUITE_DIST,
      connection: NETSUITE,
      orderCount: 128,
      conflictIds: conflictIds("sku", 128),
      severity: "medium",
      dueAt: due(24),
      owner: null,
      explanation:
        "NetSuite has no item with this code. Create or sync it in NetSuite, or match it to an item that exists.",
      erpSaid: "no NetSuite item with itemid 'DOES-NOT-EXIST-SKU'",
      quote: null,
      aiHint: null,
      orders: refs(
        [
          "PO-demo-unknown-sku",
          "PO-48201-145537",
          "PO-48201-145723",
          "PO-48207-145801",
          "PO-48209-145822",
          "PO-48211-145840",
        ],
        SUMMIT,
      ),
      choices: choices("sku", [
        [
          "It now exists in NetSuite, retry all 128",
          "We resend all 128 orders, 8 at a time, within NetSuite's request limit.",
          "Retry 128 orders",
          "resolve",
        ],
        [
          "Match it to another item",
          "Opens product codes for NetSuite 1234567. All 128 orders resend after you match.",
          "Match product",
          "wait",
        ],
        [
          "Reject the orders",
          "Each reseller is told an item is not available.",
          "Reject 128 orders",
          "resolve",
        ],
      ]),
      state: "open",
      outcome: null,
    },
    {
      id: "addr",
      title: "Shipping address has no postal code",
      type: "address_problem",
      subsidiary: NETSUITE_DIST,
      connection: NETSUITE,
      orderCount: 2,
      conflictIds: conflictIds("addr", 2),
      severity: "medium",
      dueAt: due(26),
      owner: null,
      explanation:
        'The address "Somewhere, Unknown" came from the reseller\'s order. Usually only the reseller can correct it.',
      erpSaid: "Invalid shipping address 'Somewhere, Unknown': missing a postal code.",
      quote: null,
      aiHint: null,
      orders: refs(["PO-48204-145537", "PO-48204-145723"], SUMMIT),
      choices: choices("addr", [
        [
          "Ask the reseller to correct it",
          'They get a "Needs correction" update with the reason.',
          "Send to reseller",
          "wait",
        ],
        [
          "Enter the address yourself",
          "For when the reseller gave you the address by phone or email.",
          "Edit address",
          "wait",
        ],
      ]),
      state: "open",
      outcome: null,
    },
  ];
}

export const incidentFixtures: ConnectionIncident[] = [
  { connection: { id: "sap-us", name: "Northwind SAP, US" }, problem: "cant_sign_in", waitingOrders: 7 },
];
