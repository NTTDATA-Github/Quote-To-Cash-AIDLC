import { describe, expect, it } from "vitest";
import { buildOrderFixtures, fixtureOrderId } from "@/data/orders/fixtures";
import { poCsv, toCsv } from "./csv";
import { toOrderFilter, validateOrdersSearch } from "./search";
import { formatDayTime, formatTime, pageCaption } from "./wording";

describe("validateOrdersSearch", () => {
  it("keeps valid filters", () => {
    expect(
      validateOrdersSearch({
        range: "7d",
        problem: true,
        q: "  CDW-PO  ",
        status: "held",
        subsidiary: "sub-meridian",
        page: 2,
      }),
    ).toEqual({
      range: "7d",
      problem: true,
      q: "CDW-PO",
      status: "held",
      subsidiary: "sub-meridian",
      page: 2,
    });
  });

  it("accepts string forms of booleans and numbers", () => {
    expect(validateOrdersSearch({ problem: "true", page: "3", q: 10422 })).toEqual({
      problem: true,
      page: 3,
      q: "10422",
    });
  });

  it("drops unknown or malformed values", () => {
    expect(
      validateOrdersSearch({
        range: "1y",
        problem: "yes",
        q: "   ",
        status: "lost",
        subsidiary: "<script>",
        page: 1,
        other: "x",
      }),
    ).toEqual({});
    expect(validateOrdersSearch({ page: 2.5, q: "x".repeat(300) }).q).toHaveLength(100);
  });

  it("turns URL state into an API filter starting at page 1", () => {
    expect(toOrderFilter({ status: "closed" })).toEqual({ status: "closed", page: 1 });
  });
});

describe("toCsv", () => {
  it("quotes values with commas, quotes and line breaks", () => {
    expect(toCsv([["a", 'say "hi"', "x,y", 3], ["line\nbreak"]])).toBe(
      'a,"say ""hi""","x,y",3\r\n"line\nbreak"\r\n',
    );
  });

  it("writes one row per order line", () => {
    const order = buildOrderFixtures().find((o) => o.number === "CDW-PO-10422")!;
    expect(poCsv(order).trim().split("\r\n")).toEqual([
      "PO number,Our order,Reseller,Line,Product,Reseller code,Quantity",
      "CDW-PO-10422,ord_b6cea829ac44,Summit Retail Partners,1,Northwind 14in laptop,7723410,25",
      "CDW-PO-10422,ord_b6cea829ac44,Summit Retail Partners,2,Northwind USB4 dock,7723418,25",
    ]);
  });
});

describe("wording", () => {
  it("captions a page", () => {
    expect(pageCaption(1, 25, 12480)).toBe("1–25 of 12,480");
    expect(pageCaption(2, 25, 30)).toBe("26–30 of 30");
    expect(pageCaption(1, 25, 0)).toBe("0 of 0");
  });

  it("shows times in IST", () => {
    expect(formatDayTime("2025-12-07T09:22:00.000Z")).toBe("7 Dec 14:52 IST");
    expect(formatTime("2025-12-07T09:22:00.000Z")).toBe("14:52");
  });
});

describe("order fixtures", () => {
  it("are 30 orders, newest first, with stable IDs", () => {
    const orders = buildOrderFixtures();
    expect(orders).toHaveLength(30);
    expect(orders[0]?.number).toBe("CDW-PO-10422");
    expect(new Set(orders.map((o) => o.id)).size).toBe(30);
    expect(fixtureOrderId("PO-10431")).toMatch(/^ord_[0-9a-f]{12}$/);
    expect(fixtureOrderId("PO-10431")).toBe(fixtureOrderId("PO-10431"));
  });
});
