import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

async function openList(url = "/setup/subsidiaries") {
  const user = userEvent.setup();
  const app = renderApp(url);
  const nav = await screen.findByRole("navigation", { name: "Subsidiaries" });
  return { user, nav, ...app };
}

function rowNames(nav: HTMLElement) {
  return within(nav)
    .getAllByRole("link")
    .map((a) => a.querySelector("span span")?.textContent);
}

describe("Subsidiaries list", () => {
  it("groups by connection with ERP companies and problem badges", async () => {
    const { nav } = await openList();
    const items = within(nav).getAllByRole("listitem");
    expect(items.map((i) => i.textContent?.split("ERP company")[0])).toEqual([
      "NetSuite 1234567",
      "NetSuite Distribution",
      "Meridian Wholesale Group▲2 held",
      "Cascade Trading Partners",
      "NetSuite 7654321",
      "Brightline Wholesale Co.",
      "Northwind SAP, EU",
      "Northwind EU",
      "Northwind Nordics",
      "Northwind SAP, US",
      "Northwind US✕Waiting",
      "Northstar Odoo",
      "Northstar Distribution",
    ]);
    expect(within(nav).getByRole("link", { name: /Meridian/ })).toHaveTextContent("ERP company 4");
    expect(within(nav).getByRole("link", { name: /Northwind EU/ })).toHaveTextContent(
      "ERP company: sales org 1010, ch 20",
    );
    expect(screen.getByText("1–8 of 8 subsidiaries")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
  });

  it("can list without grouping and filter to the ones that need setup", async () => {
    const { user, nav } = await openList();
    await user.selectOptions(screen.getByRole("combobox", { name: "Group by" }), "none");
    expect(within(nav).queryByText("NetSuite 1234567")).not.toBeInTheDocument();
    expect(rowNames(nav)[0]).toBe("Brightline Wholesale Co.");

    await user.click(screen.getByRole("button", { name: "Needs setup" }));
    expect(screen.getByRole("button", { name: "Needs setup" })).toHaveAttribute("aria-pressed", "true");
    expect(rowNames(nav)).toEqual(["Meridian Wholesale Group", "Northwind US"]);
    expect(screen.getByText("1–2 of 2 subsidiaries")).toBeInTheDocument();

    await user.type(screen.getByRole("textbox", { name: "Search subsidiaries" }), "zzz");
    expect(screen.getByText("No subsidiaries match.")).toBeInTheDocument();
  });

  it("shows the first subsidiary on the index and the one in the URL otherwise", async () => {
    const { nav } = await openList();
    expect(
      await screen.findByRole("heading", { name: "NetSuite Distribution", level: 2 }),
    ).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: /NetSuite Distribution/ })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("selects a subsidiary by URL and shows where its orders go", async () => {
    const { nav } = await openList("/setup/subsidiaries/sub-meridian");
    expect(await screen.findByRole("heading", { name: "Meridian Wholesale Group" })).toBeInTheDocument();
    expect(within(nav).getByRole("link", { name: /Meridian/ })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Receiving orders")).toBeInTheDocument();
    const header = screen.getByText("Receiving orders").closest("section")!;
    expect(header).toHaveTextContent("US · English");
    expect(within(header).getByText("Subsidiary ID")).toBeInTheDocument();

    const where = screen.getByRole("region", { name: "Where its orders go" });
    expect(within(where).getByRole("link", { name: "NetSuite 1234567" })).toHaveAttribute(
      "href",
      "/setup/connections/ns-1234567",
    );
    expect(where).toHaveTextContent("Working");
    expect(where).toHaveTextContent(
      "Also used by NetSuite Distribution and Cascade Trading Partners, each under its own ERP company",
    );
    expect(where).toHaveTextContent(
      'ERP company (NetSuite subsidiary ID)4 ✓ "Meridian Wholesale Group" in NetSuite',
    );
    expect(where).toHaveTextContent("Location12 Dallas DC");
    expect(where).toHaveTextContent("CurrencyUSD");
    expect(where).toHaveTextContent("Time zoneAmerica/Chicago");

    const rules = screen.getByRole("region", { name: "Order status translation" });
    expect(within(rules).getByRole("link", { name: "NetSuite status rules (v3)" })).toHaveAttribute(
      "href",
      "/setup/erp-types/netsuite/status?version=3",
    );
  });

  it("pauses and resumes orders", async () => {
    const { user } = await openList("/setup/subsidiaries/sub-cascade");
    await user.click(await screen.findByRole("button", { name: "Pause orders" }));
    expect(await screen.findByRole("button", { name: "Resume orders" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Subsidiaries" });
    expect(await within(nav).findByText("Paused")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resume orders" }));
    expect(await screen.findByRole("button", { name: "Pause orders" })).toBeInTheDocument();
    expect(screen.getByText("Receiving orders")).toBeInTheDocument();
  });

  it("asks for approval to change where orders go, without moving yet", async () => {
    const { user } = await openList("/setup/subsidiaries/sub-brightline");
    await user.click(await screen.findByRole("button", { name: "Change where orders go" }));
    const dialog = screen.getByRole("dialog", { name: "Change where orders go" });

    fireEvent.change(within(dialog).getByLabelText(/Switch-over date/), { target: { value: "2020-01-01" } });
    await user.click(within(dialog).getByRole("button", { name: "Send for approval" }));
    expect(await within(dialog).findByText("Pick the connection to move to.")).toBeInTheDocument();
    expect(within(dialog).getByText("Pick today or a later date.")).toBeInTheDocument();

    await user.selectOptions(within(dialog).getByRole("combobox", { name: /Move to/ }), "sap-eu");
    await user.type(within(dialog).getByRole("textbox", { name: /Sales organization/ }), "1030");
    fireEvent.change(within(dialog).getByLabelText(/Switch-over date/), { target: { value: "2099-03-04" } });
    await user.click(within(dialog).getByRole("button", { name: "Send for approval" }));

    expect(
      await screen.findByText("Waiting for approval: moves to Northwind SAP, EU on 4 Mar 2099"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const where = screen.getByRole("region", { name: "Where its orders go" });
    expect(within(where).getByRole("link", { name: "NetSuite 7654321" })).toBeInTheDocument();
    expect(within(where).getByRole("button", { name: "Change where orders go" })).toBeDisabled();
  });

  it("shows the top resellers and expands to all of them", async () => {
    const { user } = await openList("/setup/subsidiaries/sub-meridian");
    const panel = await screen.findByRole("region", {
      name: "Resellers who buy from Meridian Wholesale Group",
    });
    const table = within(panel).getByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "Summit Retail Partners10511214",
      "CDW1058796",
      "Contoso Retail▲ Not set, orders held0",
    ]);
    expect(panel).toHaveTextContent("Top 3 of 46 by orders in the last 30 days.");
    expect(within(panel).getByRole("link", { name: "Add reseller" })).toHaveAttribute(
      "href",
      "/setup/resellers/new",
    );

    await user.click(within(panel).getByRole("button", { name: "View all 46" }));
    await within(panel).findByText("Sample reseller 46");
    expect(within(within(panel).getByRole("table")).getAllByRole("row")).toHaveLength(47);
    expect(panel).toHaveTextContent("All 46, by orders in the last 30 days.");
  });

  it("matches an unmatched product code", async () => {
    const { user } = await openList("/setup/subsidiaries/sub-meridian");
    const products = await screen.findByRole("region", { name: "Products" });
    expect(products).toHaveTextContent("142 matched · 1 not matched");
    expect(products).toHaveTextContent(
      "Product codes belong to NetSuite account 1234567, so all 3 of its subsidiaries share them.",
    );

    await user.click(within(products).getByRole("button", { name: "Match NW-MON-27" }));
    await user.click(within(products).getByRole("button", { name: "Save match" }));
    expect(within(products).getByText("Enter the NetSuite item code.")).toBeInTheDocument();

    await user.type(
      within(products).getByRole("textbox", { name: /NetSuite code for NW-MON-27/ }),
      "MON-27-BLK",
    );
    await user.click(within(products).getByRole("button", { name: "Save match" }));
    expect(await within(products).findByText("143")).toBeInTheDocument();
    expect(products).not.toHaveTextContent("not matched");
    expect(within(products).queryByRole("button", { name: /Match/ })).not.toBeInTheDocument();
  });
});

describe("Add subsidiary", () => {
  async function openAdd() {
    const app = await openList("/setup/subsidiaries/new");
    const dialog = await screen.findByRole("dialog", { name: "Add subsidiary" });
    await within(dialog).findByRole("radio", { name: /NetSuite 1234567/ });
    return { ...app, dialog };
  }

  it("adds one under a free ERP company of a list-type connection", async () => {
    const { user, dialog, router } = await openAdd();
    expect(within(dialog).getByRole("radio", { name: /NetSuite 1234567/ })).toBeChecked();
    expect(within(dialog).getByRole("link", { name: "Connect a new ERP" })).toHaveAttribute(
      "href",
      "/setup/connections/new",
    );
    expect(within(dialog).getByRole("radio", { name: /Meridian Wholesale Group/ })).toBeDisabled();
    expect(within(dialog).getByRole("radio", { name: /NetSuite Distribution/ })).toBeDisabled();
    const harbor = within(dialog).getByRole("radio", { name: /Harbor Supply Co\./ });
    expect(harbor).toBeEnabled();
    expect(harbor).toBeChecked();
    expect(within(dialog).getByRole("textbox", { name: /Currency/ })).toHaveValue("USD");

    await user.click(within(dialog).getByRole("button", { name: "Add subsidiary" }));
    expect(await within(dialog).findByText("Enter the company name.")).toBeInTheDocument();

    await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "Harbor Supply Co.");
    await user.click(within(dialog).getByRole("button", { name: "Add subsidiary" }));

    expect(await screen.findByRole("heading", { name: "Harbor Supply Co.", level: 2 })).toBeInTheDocument();
    expect(router.state.location.pathname).toMatch(/^\/setup\/subsidiaries\/sub-/);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Where its orders go" })).toHaveTextContent(
      '✓ "Harbor Supply Co." in NetSuite',
    );
  });

  it("adds one under an SAP sales area typed by hand", async () => {
    const { user, dialog } = await openAdd();
    await user.click(within(dialog).getByRole("radio", { name: /Northwind SAP, EU/ }));
    expect(within(dialog).queryByRole("radio", { name: /Harbor/ })).not.toBeInTheDocument();
    expect(within(dialog).getByText(/SAP has no list we can read here/)).toBeInTheDocument();
    expect(within(dialog).getByRole("textbox", { name: /Currency/ })).toHaveValue("EUR");

    await user.type(within(dialog).getByRole("textbox", { name: /^Name/ }), "Northwind Benelux");
    await user.type(within(dialog).getByRole("textbox", { name: /Sales organization/ }), "10");
    await user.click(within(dialog).getByRole("button", { name: "Add subsidiary" }));
    expect(await within(dialog).findByText("4 letters or digits, e.g. 1030")).toBeInTheDocument();
    expect(within(dialog).getByText("2 letters or digits, e.g. 10")).toBeInTheDocument();

    await user.type(within(dialog).getByRole("textbox", { name: /Sales organization/ }), "30");
    await user.type(within(dialog).getByRole("textbox", { name: /Distribution channel/ }), "10");
    await user.type(within(dialog).getByRole("textbox", { name: /Division/ }), "00");
    await user.click(within(dialog).getByRole("button", { name: "Add subsidiary" }));

    expect(await screen.findByRole("heading", { name: "Northwind Benelux", level: 2 })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Where its orders go" })).toHaveTextContent(
      "Sales org 1030 · channel 10 · division 00",
    );
  });

  it("goes back to the list when closed", async () => {
    const { user, dialog, router } = await openAdd();
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/setup/subsidiaries");
  });
});
