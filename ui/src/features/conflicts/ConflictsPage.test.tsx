import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { fixtureOrderId } from "@/data/orders/fixtures";
import { renderApp } from "@/test/renderApp";

async function openConflicts(url = "/conflicts") {
  const user = userEvent.setup();
  const app = renderApp(url);
  await screen.findByRole("heading", { name: "Conflicts", level: 1 });
  await screen.findByRole("combobox", { name: "Type" });
  return { user, ...app };
}

function causes() {
  return within(screen.getByRole("list", { name: "Causes" })).getAllByRole("button");
}

function detail() {
  return screen.getByRole("complementary");
}

describe("Conflicts", () => {
  it("shows the incident banner, the summary and the causes by due time", async () => {
    await openConflicts();
    expect(
      screen.getByText(
        "Orders the ERP refused or that need a decision. Repeated problems are grouped, so you fix each cause once.",
      ),
    ).toBeInTheDocument();

    const banner = screen.getByRole("alert");
    expect(banner).toHaveTextContent("Northwind SAP, US can't sign in.");
    expect(banner).toHaveTextContent("7 orders are waiting, none lost.");
    expect(within(banner).getByRole("link", { name: "Fix sign-in" })).toHaveAttribute(
      "href",
      "/setup/connections/sap-us",
    );

    expect(screen.getByRole("heading", { name: "5 causes · 135 orders" })).toBeInTheDocument();
    expect(screen.getByText("2 overdue · 4 unassigned · sorted by due time")).toBeInTheDocument();
    expect(screen.getByText("1–5 of 5 causes · 25 per page")).toBeInTheDocument();

    const rows = causes();
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining("Odoo did not respond"),
      expect.stringContaining("Customer on credit hold"),
      expect.stringContaining("Price differs for ANVIL"),
      expect.stringContaining("Product not in NetSuite: DOES-NOT-EXIST-SKU"),
      expect.stringContaining("Shipping address has no postal code"),
    ]);
    expect(rows[0]).toHaveTextContent("Overdue 9d");
    expect(rows[0]).toHaveTextContent("operator1");
    expect(rows[1]).toHaveTextContent("AI hint");
    expect(rows[1]).toHaveTextContent("✕High");
    expect(rows[2]).toHaveTextContent("Due in 5h");
    expect(rows[3]).toHaveTextContent("▲Medium");
    expect(within(rows[1]!).getByText("Overdue 2d")).toHaveClass(/overdue/);

    expect(rows[0]).toHaveAttribute("aria-current", "true");
    expect(within(detail()).getByRole("heading", { name: "Odoo did not respond" })).toBeInTheDocument();
  });

  it("selects a group, syncs it to the URL and changes the action with the choice", async () => {
    const { user, router } = await openConflicts();
    await user.click(causes()[3]!);
    expect(router.state.location.search).toEqual({ group: "sku" });
    expect(causes()[3]).toHaveAttribute("aria-current", "true");
    expect(causes()[0]).toHaveAttribute("aria-current", "false");

    const panel = detail();
    expect(within(panel).getByText("128 orders · NetSuite Distribution")).toBeInTheDocument();
    expect(within(panel).getByLabelText("What the ERP said")).toHaveTextContent(
      "no NetSuite item with itemid 'DOES-NOT-EXIST-SKU'",
    );
    expect(within(panel).getByRole("heading", { name: "Orders · first 5 of 128" })).toBeInTheDocument();
    const orderLinks = within(panel).getAllByRole("link", { name: /^PO-/ });
    expect(orderLinks).toHaveLength(5);
    expect(orderLinks[0]).toHaveAttribute("href", `/orders/${fixtureOrderId("PO-demo-unknown-sku")}`);
    expect(
      within(panel).getByRole("link", {
        name: "Show every problem order for NetSuite Distribution in Orders",
      }),
    ).toHaveAttribute("href", "/orders?problem=true&subsidiary=sub-netsuite-distribution");

    const choices = within(panel).getByRole("group", { name: "What do you want to do?" });
    expect(within(choices).getAllByRole("radio")).toHaveLength(3);
    expect(within(panel).getByRole("button", { name: "Retry 128 orders" })).toBeInTheDocument();
    await user.click(within(choices).getByRole("radio", { name: /Reject the orders/ }));
    expect(within(panel).getByRole("button", { name: "Reject 128 orders" })).toBeInTheDocument();
    await user.click(within(choices).getByRole("radio", { name: /Match it to another item/ }));
    expect(within(panel).getByRole("button", { name: "Match product" })).toBeInTheDocument();
  });

  it("filters from the URL and from the filter row", async () => {
    const { user, router } = await openConflicts("/conflicts?type=price_mismatch");
    expect(screen.getByRole("combobox", { name: "Type" })).toHaveValue("price_mismatch");
    expect(causes()).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "1 cause · 2 orders" })).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "Subsidiary" }), "sub-northstar");
    expect(router.state.location.search).toEqual({ subsidiary: "sub-northstar" });
    expect(causes().map((r) => r.textContent)).toEqual([expect.stringContaining("Odoo did not respond")]);

    await user.selectOptions(screen.getByRole("combobox", { name: "Subsidiary" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "Assigned" }), "unassigned");
    expect(causes()).toHaveLength(4);

    await user.selectOptions(screen.getByRole("combobox", { name: "Assigned" }), "me");
    expect(screen.getByText("No conflicts match these filters.")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Assigned" }), "anyone");
    await user.type(screen.getByRole("searchbox", { name: "Search conflicts" }), "PO-48204");
    expect(causes().map((r) => r.textContent)).toEqual([expect.stringContaining("Shipping address")]);
  });

  it("assigns a group to me", async () => {
    const { user } = await openConflicts("/conflicts?group=hold");
    const panel = detail();
    await user.click(within(panel).getByRole("button", { name: "Assign to me" }));
    expect(await within(panel).findByText("Assigned to you")).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Assign to me" })).not.toBeInTheDocument();
    expect(causes()[1]).toHaveTextContent("Sample Operator");
    expect(screen.getByText("2 overdue · 3 unassigned · sorted by due time")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Assigned" }), "me");
    expect(causes().map((r) => r.textContent)).toEqual([expect.stringContaining("Customer on credit hold")]);
  });

  it("shows the quote and AI hint, and asks for approval when the choice needs it", async () => {
    const { user } = await openConflicts("/conflicts?group=price");
    const panel = detail();
    expect(within(panel).getByText(/qot_5439f4160cdb/)).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "Open in the reseller's quotes" })).toHaveAttribute(
      "href",
      "/setup/resellers/tnt_demo",
    );
    expect(within(panel).getByRole("heading", { name: "AI hint · check before acting" })).toBeInTheDocument();

    await user.click(within(panel).getByRole("radio", { name: /Honour the quote, 19.99/ }));
    await user.click(within(panel).getByRole("button", { name: "Ask for approval" }));

    const status = await within(panel).findByRole("status");
    expect(status).toHaveTextContent("Waiting for approval");
    expect(status).toHaveTextContent("Waiting for an Admin to approve");
    expect(within(panel).queryByRole("group", { name: "What do you want to do?" })).not.toBeInTheDocument();
    expect(causes()[2]).toHaveTextContent("Price differs for ANVIL");
  });

  it("resolves a group with a note and moves it to Resolved", async () => {
    const { user, router } = await openConflicts();
    const panel = detail();
    expect(within(panel).getByRole("heading", { name: "Odoo did not respond" })).toBeInTheDocument();
    await user.type(within(panel).getByRole("textbox", { name: /Note/ }), "Odoo is back");
    await user.click(within(panel).getByRole("button", { name: "Retry 1 order" }));

    const status = await within(panel).findByRole("status");
    expect(status).toHaveTextContent("Resolved: Retry now. Saved on each order's history.");
    expect(status).toHaveTextContent("Note: Odoo is back");
    expect(router.state.location.search).toEqual({ group: "odoo" });
    expect(causes().map((r) => r.textContent)).not.toContainEqual(expect.stringContaining("Odoo"));
    // Earlier tests in this file assigned "hold" and "price" to me; the store lives for the whole file.
    expect(screen.getByText("1 overdue · 2 unassigned · sorted by due time")).toBeInTheDocument();

    await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "resolved");
    expect(causes().map((r) => r.textContent)).toEqual([expect.stringContaining("Odoo did not respond")]);
  });

  it("lists every order of the filtered groups", async () => {
    const { user, router } = await openConflicts(
      "/conflicts?view=every&subsidiary=sub-netsuite-distribution",
    );
    const table = screen.getByRole("table", { name: "Orders with a conflict" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(12);
    expect(rows[0]).toHaveTextContent("PO-48202-145537");
    expect(rows[0]).toHaveTextContent("Customer on credit hold");
    expect(screen.getByText("Showing 12 of 134 orders · sorted by due time")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Grouped by cause" }));
    expect(router.state.location.search).toEqual({ subsidiary: "sub-netsuite-distribution" });
    expect(causes()).toHaveLength(4);
  });
});
