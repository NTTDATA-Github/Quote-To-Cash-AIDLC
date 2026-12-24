import { describe, expect, it } from "vitest";
import { buildConflictFixtures } from "@/data/conflicts/fixtures";
import { FIXTURE_NOW } from "@/data/orders/fixtures";
import { describeDue, everyOrder, filterGroups, pickSelected, summarize } from "./board";
import { validateConflictsSearch } from "./search";

const asOf = "2025-12-09T12:00:00.000Z";

describe("describeDue", () => {
  it("says how overdue or how soon", () => {
    expect(describeDue("2025-12-07T12:00:00.000Z", asOf)).toEqual({ text: "Overdue 2d", overdue: true });
    expect(describeDue("2025-12-09T09:00:00.000Z", asOf)).toEqual({ text: "Overdue 3h", overdue: true });
    expect(describeDue("2025-12-09T17:00:00.000Z", asOf)).toEqual({ text: "Due in 5h", overdue: false });
    expect(describeDue("2025-12-10T14:00:00.000Z", asOf)).toEqual({ text: "Due in 1d", overdue: false });
    expect(describeDue("2025-12-09T12:10:00.000Z", asOf)).toEqual({ text: "Due in 1h", overdue: false });
  });
});

describe("filterGroups and summarize", () => {
  const groups = buildConflictFixtures();

  it("sorts open groups by due time and summarises them", () => {
    const listed = filterGroups(groups, {}, "Sample Operator");
    expect(listed.map((g) => g.id)).toEqual(["odoo", "hold", "price", "sku", "addr"]);
    expect(summarize(listed, FIXTURE_NOW)).toEqual({
      title: "5 causes · 135 orders",
      detail: "2 overdue · 4 unassigned · sorted by due time",
    });
  });

  it("filters by type, subsidiary, owner, state and text", () => {
    const ids = (search: Parameters<typeof filterGroups>[1], me = "operator1") =>
      filterGroups(groups, search, me).map((g) => g.id);
    expect(ids({ type: "customer_on_hold" })).toEqual(["hold"]);
    expect(ids({ type: "product_not_found" })).toEqual(["sku"]);
    expect(ids({ type: "address_problem" })).toEqual(["addr"]);
    expect(ids({ subsidiary: "sub-northstar" })).toEqual(["odoo"]);
    expect(ids({ owner: "me" })).toEqual(["odoo"]);
    expect(ids({ owner: "unassigned" })).toEqual(["hold", "price", "sku", "addr"]);
    expect(ids({ state: "resolved" })).toEqual([]);
    expect(ids({ q: "anvil" })).toEqual(["price"]);
    expect(ids({ q: "PO-48207" })).toEqual(["sku"]);
  });

  it("keeps the selected group even when filtered out, else picks the first", () => {
    const listed = filterGroups(groups, { type: "price_mismatch" }, "x");
    expect(pickSelected(groups, listed, "sku")?.id).toBe("sku");
    expect(pickSelected(groups, listed, undefined)?.id).toBe("price");
    expect(pickSelected(groups, listed, "missing")?.id).toBe("price");
  });

  it("lists the orders of the groups", () => {
    const rows = everyOrder(filterGroups(groups, { type: "price_mismatch" }, "x"));
    expect(rows.map((r) => r.number)).toEqual(["PO-48203-145537", "PO-48203-145723"]);
  });

  it("counts one cause in the singular", () => {
    expect(summarize(groups.slice(0, 1), FIXTURE_NOW).title).toBe("1 cause · 1 order");
  });
});

describe("validateConflictsSearch", () => {
  it("keeps valid values and drops defaults and junk", () => {
    expect(
      validateConflictsSearch({
        group: "sku",
        q: " anvil ",
        type: "price_mismatch",
        subsidiary: "sub-meridian",
        owner: "me",
        state: "resolved",
        view: "every",
      }),
    ).toEqual({
      group: "sku",
      q: "anvil",
      type: "price_mismatch",
      subsidiary: "sub-meridian",
      owner: "me",
      state: "resolved",
      view: "every",
    });
    expect(
      validateConflictsSearch({
        group: "<x>",
        type: "late",
        owner: "anyone",
        state: "open",
        view: "grouped",
        q: 3,
      }),
    ).toEqual({});
  });
});
