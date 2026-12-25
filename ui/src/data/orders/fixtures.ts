/* FICTIONAL SAMPLE DATA from the Admin console design. Not seed data. */
import type { Delivery, Named, OrderDetail, OrderEvent, OrderLine, OrderStatus } from "./types";

/** The fixtures' "now": 9 Dec, 15:04 IST. Ranges and relative times are measured from it. */
export const FIXTURE_NOW = "2025-12-09T09:34:00.000Z";

/** An ISO instant from a day and a time in IST, the time zone the design shows. */
export function ist(day: string, time: string): string {
  return new Date(`${day}T${time}:00+05:30`).toISOString();
}

export const resellers = {
  tnt_demo: { id: "tnt_demo", name: "Summit Retail Partners", shortName: "Summit Retail" },
  tnt_cdw: { id: "tnt_cdw", name: "CDW", shortName: "CDW" },
  tnt_contoso: { id: "tnt_contoso", name: "Contoso Retail", shortName: "Contoso Retail" },
  tnt_litware: { id: "tnt_litware", name: "Litware", shortName: "Litware" },
} as const;

type ResellerKey = keyof typeof resellers;

interface Connection extends Named {
  erpName: string;
  itemPrefix: string;
}

const connections = {
  "sap-eu": { id: "sap-eu", name: "Northwind SAP, EU", erpName: "SAP", itemPrefix: "MAT" },
  "sap-us": { id: "sap-us", name: "Northwind SAP, US", erpName: "SAP", itemPrefix: "MAT" },
  "ns-1234567": { id: "ns-1234567", name: "NetSuite 1234567", erpName: "NetSuite", itemPrefix: "NS" },
  "ns-7654321": { id: "ns-7654321", name: "NetSuite 7654321", erpName: "NetSuite", itemPrefix: "NS" },
  "northstar-odoo": { id: "northstar-odoo", name: "Northstar Odoo", erpName: "Odoo", itemPrefix: "ODO" },
} satisfies Record<string, Connection>;

type ConnectionKey = keyof typeof connections;

export const subsidiaries = {
  "sub-netsuite-distribution": { name: "NetSuite Distribution", connection: "ns-1234567" },
  "sub-meridian": { name: "Meridian Wholesale Group", connection: "ns-1234567" },
  "sub-cascade": { name: "Cascade Trading Partners", connection: "ns-1234567" },
  "sub-brightline": { name: "Brightline Wholesale Co.", connection: "ns-7654321" },
  "sub-northwind-eu": { name: "Northwind EU", connection: "sap-eu" },
  "sub-northwind-us": { name: "Northwind US", connection: "sap-us" },
  "sub-northstar": { name: "Northstar Distribution", connection: "northstar-odoo" },
} satisfies Record<string, { name: string; connection: ConnectionKey }>;

type SubsidiaryKey = keyof typeof subsidiaries;

export const subsidiaryList: Named[] = Object.entries(subsidiaries).map(([id, s]) => ({ id, name: s.name }));

/** A stable, made-up order ID for a PO number, so other fixtures can link to the same order. */
export function fixtureOrderId(number: string): string {
  const hash = (seed: number) => {
    let h = seed;
    for (const ch of number) {
      h ^= ch.charCodeAt(0);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h.toString(16).padStart(8, "0");
  };
  return `ord_${hash(2166136261)}${hash(374761393).slice(0, 4)}`;
}

const ENDPOINTS: Record<ResellerKey, { id: string; url: string }[]> = {
  tnt_demo: [
    { id: "ep-demo-1", url: "mock-reseller…/hooks" },
    { id: "ep-demo-2", url: "tech-solutions…/hooks" },
  ],
  tnt_cdw: [{ id: "ep-cdw-1", url: "cdw-orders…/hooks" }],
  tnt_contoso: [{ id: "ep-contoso-1", url: "contoso-retail…/hooks" }],
  tnt_litware: [{ id: "ep-litware-1", url: "litware…/updates" }],
};

export function endpointsFor(resellerId: string): { id: string; url: string }[] {
  const key = Object.keys(resellers).find((k): k is ResellerKey => k === resellerId);
  return key ? ENDPOINTS[key] : [];
}

const PRODUCTS = [
  { product: "Northwind 14in laptop", resellerCode: "7723410", item: "LAP-14" },
  { product: "Northwind USB4 dock", resellerCode: "7723418", item: "DOCK-U4" },
];

const NATIVE_STATUS: Record<OrderStatus, string> = {
  confirmed: "Pending Fulfillment",
  closed: "Billed",
  waiting: "",
  rejected: "",
  held: "",
};

interface Seed {
  number: string;
  /** BE-04: True when `number` stands in for a real PO — the reseller sent none, so it
   * is our own order id or the ERP's own order number instead. */
  numberIsErpNative?: boolean;
  id?: string;
  status: OrderStatus;
  reseller: ResellerKey;
  subsidiary: SubsidiaryKey;
  receivedAt: string;
  /** Why it is rejected, held or waiting. */
  reason?: string;
}

function plusMinutes(iso: string, minutes: number): string {
  return new Date(new Date(iso).getTime() + minutes * 60_000).toISOString();
}

function buildLines(seed: Seed, index: number, connection: Connection): OrderLine[] {
  const qty = ((index % 4) + 1) * 5;
  return PRODUCTS.map((p, i) => {
    const done = seed.status === "closed" ? qty : 0;
    return {
      id: `line-${index}-${i}`,
      product: p.product,
      resellerCode: p.resellerCode,
      erpItem: `${connection.itemPrefix}-${p.item}`,
      ordered: qty,
      shipped: done,
      invoiced: done,
    };
  });
}

function buildOrder(seed: Seed, index: number): OrderDetail {
  const reseller = resellers[seed.reseller];
  const sub = subsidiaries[seed.subsidiary];
  const connection: Connection = connections[sub.connection];
  const id = seed.id ?? fixtureOrderId(seed.number);
  const lines = buildLines(seed, index, connection);
  const units = lines.reduce((sum, l) => sum + l.ordered, 0);
  const at = seed.receivedAt;
  const sent = seed.status === "confirmed" || seed.status === "closed";
  const erpOrderNumber = sent ? `SO-${String(87000 + index * 37)}` : null;

  const events: OrderEvent[] = [
    {
      id: `${id}-received`,
      kind: "received",
      at,
      from: reseller.name,
      channel: "Through their order API.",
      lines: lines.length,
      units,
    },
    { id: `${id}-checked`, kind: "checked", at, summary: "Not a duplicate. Both products matched." },
  ];
  if (sent && erpOrderNumber) {
    events.push(
      {
        id: `${id}-sent`,
        kind: "sent",
        at: plusMinutes(at, 1),
        erpName: connection.erpName,
        erpOrderNumber,
        where: `in ${connection.name}`,
        setupUsed: `${connection.erpName} v3`,
        request: `POST /orders\nAuthorization: •••• (redacted)\n\n{ "externalRef": "${seed.number}", "lines": ${lines.length} }`,
      },
      {
        id: `${id}-status`,
        kind: "status_read",
        at: plusMinutes(at, 6),
        erpName: connection.erpName,
        status: seed.status,
        nativeValue: NATIVE_STATUS[seed.status],
      },
      {
        id: `${id}-update`,
        kind: "update_sent",
        at: plusMinutes(at, 6),
        status: seed.status,
        deliveries: endpointsFor(reseller.id).map((e) => ({
          endpointId: e.id,
          endpoint: e.url,
          state: "delivered",
          at: plusMinutes(at, 6),
          attempts: 1,
        })),
      },
    );
  } else if (seed.status === "waiting") {
    events.push({ id: `${id}-waiting`, kind: "waiting", at: plusMinutes(at, 1), reason: seed.reason ?? "" });
  } else {
    events.push({
      id: `${id}-refused`,
      kind: "refused",
      at: plusMinutes(at, 1),
      erpName: connection.erpName,
      reason: seed.reason ?? "",
    });
  }

  return {
    id,
    number: seed.number,
    numberIsErpNative: seed.numberIsErpNative ?? false,
    status: seed.status,
    reseller,
    resellerName: reseller.name,
    subsidiary: { id: seed.subsidiary, name: sub.name },
    connection: { id: connection.id, name: connection.name },
    erpName: connection.erpName,
    erpOrderNumber,
    receivedAt: at,
    hasProblem: !sent,
    events,
    lines,
  };
}

/** The order the design shows in full. */
function designOrder(): OrderDetail {
  const received = ist("2025-12-07", "14:52");
  const deliveries: Delivery[] = [
    {
      endpointId: "ep-demo-1",
      endpoint: "mock-reseller…/hooks",
      state: "delivered",
      at: ist("2025-12-07", "14:59"),
      attempts: 1,
    },
    {
      endpointId: "ep-demo-2",
      endpoint: "tech-solutions…/hooks",
      state: "failed",
      at: ist("2025-12-07", "15:04"),
      httpStatus: 503,
      attempts: 3,
      nextAttemptAt: ist("2025-12-07", "15:10"),
    },
  ];
  return {
    id: "ord_b6cea829ac44",
    number: "CDW-PO-10422",
    numberIsErpNative: false,
    status: "confirmed",
    reseller: resellers.tnt_demo,
    resellerName: resellers.tnt_demo.name,
    subsidiary: { id: "sub-netsuite-distribution", name: "NetSuite Distribution" },
    connection: { id: "ns-1234567", name: "NetSuite 1234567" },
    erpName: "NetSuite",
    erpOrderNumber: "SO-88213",
    receivedAt: received,
    hasProblem: true,
    events: [
      {
        id: "ev-10422-1",
        kind: "received",
        at: received,
        from: "Summit Retail Partners",
        channel: "Through their order API.",
        lines: 2,
        units: 50,
      },
      {
        id: "ev-10422-2",
        kind: "checked",
        at: received,
        summary: "Not a duplicate. Both products matched. Prices within 2% of the quote.",
      },
      {
        id: "ev-10422-3",
        kind: "sent",
        at: ist("2025-12-07", "14:53"),
        erpName: "NetSuite",
        erpOrderNumber: "SO-88213",
        where: "in account 1234567, subsidiary 1",
        setupUsed: "NetSuite v3",
        request: [
          "POST https://1234567.suitetalk.api.netsuite.com/services/rest/record/v1/salesOrder",
          'Authorization: OAuth realm="1234567", oauth_token="••••" (redacted)',
          "Content-Type: application/json",
          "",
          "{",
          '  "entity": { "id": "4411" },',
          '  "subsidiary": { "id": "1" },',
          '  "otherRefNum": "CDW-PO-10422",',
          '  "item": { "items": [',
          '    { "item": { "externalId": "NS-LAP-14" }, "quantity": 25 },',
          '    { "item": { "externalId": "NS-DOCK-U4" }, "quantity": 25 }',
          "  ] }",
          "}",
        ].join("\n"),
      },
      {
        id: "ev-10422-4",
        kind: "status_checks",
        at: ist("2025-12-07", "14:54"),
        until: ist("2025-12-07", "14:58"),
        checks: ["14:54", "14:55", "14:56", "14:58"].map((t) => ({
          at: ist("2025-12-07", t),
          nativeValue: "Pending Approval",
        })),
      },
      {
        id: "ev-10422-5",
        kind: "status_read",
        at: ist("2025-12-07", "14:59"),
        erpName: "NetSuite",
        status: "confirmed",
        nativeValue: "Pending Fulfillment",
      },
      {
        id: "ev-10422-6",
        kind: "update_sent",
        at: ist("2025-12-07", "14:59"),
        status: "confirmed",
        deliveries,
      },
    ],
    lines: [
      {
        id: "line-10422-1",
        product: "Northwind 14in laptop",
        resellerCode: "7723410",
        erpItem: "NS-LAP-14",
        ordered: 25,
        shipped: 0,
        invoiced: 0,
      },
      {
        id: "line-10422-2",
        product: "Northwind USB4 dock",
        resellerCode: "7723418",
        erpItem: "NS-DOCK-U4",
        ordered: 25,
        shipped: 0,
        invoiced: 0,
      },
    ],
  };
}

const CREDIT_HOLD = "You cannot save this transaction because the customer is on credit hold.";
const PRICE = "Unit price · ANVIL (reseller 19.99, ERP 24.99)";
const NO_ITEM = "no NetSuite item with itemid 'DOES-NOT-EXIST-SKU'";
const NO_POSTCODE = "Invalid shipping address 'Somewhere, Unknown': missing a postal code.";

/** Orders named in the designs (orders, conflicts and assistant screens). */
const NAMED: Seed[] = [
  {
    number: "PO-10431",
    status: "waiting",
    reseller: "tnt_contoso",
    subsidiary: "sub-northwind-us",
    receivedAt: ist("2025-12-07", "14:40"),
    reason: "Northwind SAP, US can't sign in. We send it as soon as sign-in works again.",
  },
  {
    number: "ord_b87128ea26ba",
    numberIsErpNative: true,
    id: "ord_b87128ea26ba",
    status: "rejected",
    reseller: "tnt_demo",
    subsidiary: "sub-netsuite-distribution",
    receivedAt: ist("2025-12-07", "14:21"),
    reason: "Item NS-DOCK-U4 is inactive.",
  },
  {
    number: "PO-10428",
    status: "closed",
    reseller: "tnt_litware",
    subsidiary: "sub-northwind-eu",
    receivedAt: ist("2025-12-07", "13:58"),
  },
  {
    number: "PO-10419",
    status: "held",
    reseller: "tnt_cdw",
    subsidiary: "sub-meridian",
    receivedAt: ist("2025-12-07", "13:30"),
    reason: CREDIT_HOLD,
  },
  ...["PO-48202-145537", "PO-48202-145723"].map((number, i): Seed => ({
    number,
    status: "held",
    reseller: "tnt_demo",
    subsidiary: "sub-netsuite-distribution",
    receivedAt: ist("2025-12-06", `11:${String(10 + i * 2)}`),
    reason: CREDIT_HOLD,
  })),
  ...["PO-48203-145537", "PO-48203-145723"].map((number, i): Seed => ({
    number,
    status: "held",
    reseller: "tnt_demo",
    subsidiary: "sub-netsuite-distribution",
    receivedAt: ist("2025-12-06", `10:${String(20 + i * 2)}`),
    reason: PRICE,
  })),
  ...[
    "PO-demo-unknown-sku",
    "PO-48201-145537",
    "PO-48201-145723",
    "PO-48207-145801",
    "PO-48209-145822",
    "PO-48211-145840",
  ].map((number, i): Seed => ({
    number,
    status: "rejected",
    reseller: "tnt_demo",
    subsidiary: "sub-netsuite-distribution",
    receivedAt: ist("2025-12-06", `09:${String(10 + i * 3)}`),
    reason: NO_ITEM,
  })),
  ...["PO-48204-145537", "PO-48204-145723"].map((number, i): Seed => ({
    number,
    status: "rejected",
    reseller: "tnt_demo",
    subsidiary: "sub-netsuite-distribution",
    receivedAt: ist("2025-12-05", `16:${String(30 + i * 2)}`),
    reason: NO_POSTCODE,
  })),
  {
    number: "PO-ui-demo-odoo-001",
    status: "waiting",
    reseller: "tnt_cdw",
    subsidiary: "sub-northstar",
    receivedAt: ist("2025-11-30", "10:12"),
    reason: "Odoo did not respond. We try again every 15 minutes.",
  },
  {
    number: "PO-10391",
    status: "rejected",
    reseller: "tnt_cdw",
    subsidiary: "sub-meridian",
    receivedAt: ist("2025-11-28", "12:05"),
    reason: "Price above the 2% tolerance.",
  },
  {
    number: "PO-10377",
    status: "rejected",
    reseller: "tnt_cdw",
    subsidiary: "sub-meridian",
    receivedAt: ist("2025-11-26", "09:47"),
    reason: "Reseller has no customer number.",
  },
];

/** Ordinary past orders generated from a small template, so the list has more than one page. */
function fillerSeeds(): Seed[] {
  const resellerCycle: ResellerKey[] = ["tnt_cdw", "tnt_contoso", "tnt_litware", "tnt_demo"];
  const subsidiaryCycle: SubsidiaryKey[] = [
    "sub-cascade",
    "sub-brightline",
    "sub-northwind-eu",
    "sub-meridian",
    "sub-northstar",
  ];
  const statusCycle: OrderStatus[] = ["confirmed", "closed", "closed"];
  const now = new Date(FIXTURE_NOW).getTime();
  return Array.from({ length: 10 }, (_, i) => ({
    number: `PO-${String(10300 + i * 7)}`,
    status: statusCycle[i % statusCycle.length] ?? "closed",
    reseller: resellerCycle[i % resellerCycle.length] ?? "tnt_cdw",
    subsidiary: subsidiaryCycle[i % subsidiaryCycle.length] ?? "sub-cascade",
    receivedAt: new Date(now - (i * 9 + 5) * 86_400_000).toISOString(),
  }));
}

export function buildOrderFixtures(): OrderDetail[] {
  const all = [designOrder(), ...[...NAMED, ...fillerSeeds()].map((s, i) => buildOrder(s, i))];
  return all.sort((a, b) => b.receivedAt.localeCompare(a.receivedAt));
}
