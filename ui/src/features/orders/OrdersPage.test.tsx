import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fixtureOrderId } from "@/data/orders/fixtures";
import { renderApp } from "@/test/renderApp";

async function openOrders(url = "/orders") {
  const user = userEvent.setup();
  const app = renderApp(url);
  const list = await screen.findByRole("navigation", { name: "Orders" }, { timeout: 5000 });
  return { user, list, ...app };
}

function rows(list: HTMLElement) {
  return within(list).getAllByRole("link");
}

function readBlob(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve(typeof reader.result === "string" ? reader.result : "");
    };
    reader.onerror = () => {
      reject(new Error("Couldn't read the file"));
    };
    reader.readAsText(blob);
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Orders", () => {
  it("lists orders and shows the first one's detail", async () => {
    const { list } = await openOrders();
    const first = rows(list)[0]!;
    expect(first).toHaveTextContent("CDW-PO-10422");
    expect(first).toHaveTextContent("✓Confirmed");
    expect(first).toHaveTextContent("Summit Retail · NetSuite Distribution");
    expect(first).toHaveAttribute("aria-current", "page");

    expect(await screen.findByRole("heading", { name: "CDW-PO-10422", level: 2 })).toBeInTheDocument();
    expect(screen.getByText("ord_b6cea829ac44")).toBeInTheDocument();
    expect(screen.getByText("SO-88213", { selector: "dd code" })).toBeInTheDocument();
    expect(screen.getByText("(never shown to resellers)")).toBeInTheDocument();
    expect(screen.getByText("NetSuite 1234567")).toBeInTheDocument();

    const lines = screen.getByRole("table", { name: "Lines" });
    expect(
      within(lines)
        .getAllByRole("columnheader")
        .map((h) => h.textContent),
    ).toEqual(["Product", "Reseller code", "NetSuite item", "Ordered", "Shipped", "Invoiced"]);
    expect(within(lines).getByText("NS-DOCK-U4")).toBeInTheDocument();
  });

  it("filters by status and range from the URL, and removes a filter chip", async () => {
    const { user, list, router } = await openOrders("/orders?status=rejected&range=30d");
    const statuses = rows(list).map((r) => r.textContent);
    expect(statuses.length).toBeGreaterThan(0);
    for (const s of statuses) expect(s).toContain("Rejected");
    expect(screen.queryByText("PO-10419")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Remove filter: Status: Rejected" }));
    expect(router.state.location.search).toEqual({ range: "30d" });
    expect(await within(list).findByText("PO-10419")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove filter: Last 30 days" })).toBeInTheDocument();
  });

  it("toggles Has a problem and adds a subsidiary filter from + Filter", async () => {
    const { user, router } = await openOrders();
    const problem = screen.getByRole("button", { name: "Has a problem" });
    await user.click(problem);
    expect(problem).toHaveAttribute("aria-pressed", "true");
    expect(router.state.location.search).toEqual({ problem: true });
    expect(await screen.findByText("1–19 of 19")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "+ Filter" }));
    const menu = screen.getByRole("group", { name: "Add a filter" });
    await user.selectOptions(within(menu).getByRole("combobox", { name: "Subsidiary" }), "sub-meridian");
    expect(router.state.location.search).toEqual({ problem: true, subsidiary: "sub-meridian" });
    expect(await screen.findByText("1–3 of 3")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Remove filter: Subsidiary: Meridian Wholesale Group" }),
    ).toBeInTheDocument();
  });

  it("searches by order number", async () => {
    const { user, list } = await openOrders();
    await user.type(screen.getByRole("searchbox", { name: "Search orders" }), "PO-48203");
    expect(await screen.findByText("1–2 of 2")).toBeInTheDocument();
    expect(rows(list).map((r) => r.textContent)).toEqual([
      expect.stringContaining("PO-48203-145723"),
      expect.stringContaining("PO-48203-145537"),
    ]);
  });

  it("pages through the orders", async () => {
    const { user, router } = await openOrders();
    expect(screen.getByText("1–25 of 30")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("26–30 of 30")).toBeInTheDocument();
    expect(router.state.location.search).toEqual({ page: 2 });
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Previous page" }));
    expect(await screen.findByText("1–25 of 30")).toBeInTheDocument();
  });

  it("marks the layout as a single-order view, with a back link, only when an order is explicitly selected (FE-07)", async () => {
    const { list } = await openOrders();
    const indexHeading = await screen.findByRole("heading", { name: "CDW-PO-10422", level: 2 });
    expect(indexHeading.closest('[class*="layout"]')).not.toHaveClass(/selected/);
    expect(screen.queryByRole("link", { name: /Back to orders/ })).not.toBeInTheDocument();

    const second = rows(list)[1]!;
    await userEvent.setup().click(second);

    const detailHeading = await screen.findByRole("heading", { name: "PO-10431", level: 2 });
    expect(detailHeading.closest('[class*="layout"]')).toHaveClass(/selected/);
    const back = screen.getByRole("link", { name: /Back to orders/ });
    expect(back).toHaveAttribute("href", "/orders");
  });

  it("keeps the filters when an order is selected", async () => {
    const { user, list, router } = await openOrders("/orders?problem=true");
    await screen.findByRole("heading", { name: "CDW-PO-10422", level: 2 });
    const second = rows(list)[1]!;
    expect(second).toHaveTextContent("PO-10431");
    await user.click(second);

    expect(await screen.findByRole("heading", { name: "PO-10431", level: 2 })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/orders/${fixtureOrderId("PO-10431")}`);
    expect(router.state.location.search).toEqual({ problem: true });
    const after = rows(await screen.findByRole("navigation", { name: "Orders" }));
    expect(after[1]).toHaveAttribute("aria-current", "page");
    expect(after[0]).not.toHaveAttribute("aria-current");
    expect(screen.getByRole("heading", { name: "Waiting to send" })).toBeInTheDocument();
    expect(screen.getByText("Not created yet")).toBeInTheDocument();
  });

  it("shows the timeline and expands the request and earlier checks", async () => {
    const { user } = await openOrders();
    const timeline = await screen.findByRole("list", { name: "What happened" });
    expect(within(timeline).getByText("Received from Summit Retail Partners")).toBeInTheDocument();
    expect(within(timeline).getByText("Through their order API. 2 lines, 50 units.")).toBeInTheDocument();
    expect(within(timeline).getByText(/Setup used: NetSuite v3/)).toBeInTheDocument();
    expect(
      within(timeline).getByText('NetSuite said "Pending Fulfillment", which translates to Confirmed.'),
    ).toBeInTheDocument();

    const show = within(timeline).getByRole("button", { name: "Show them" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    const checks = document.getElementById(show.getAttribute("aria-controls") ?? "");
    expect(checks).not.toBeVisible();
    await user.click(show);
    expect(show).toHaveAttribute("aria-expanded", "true");
    if (!checks) throw new Error("No checks list");
    expect(checks).toBeVisible();
    expect(within(checks).getAllByRole("listitem")).toHaveLength(4);
    expect(within(timeline).getByText("4 earlier status checks, no change")).toBeInTheDocument();

    await user.click(within(timeline).getByRole("button", { name: "See the exact request" }));
    expect(screen.getByLabelText("Request sent to NetSuite")).toHaveTextContent("(redacted)");
    await user.click(within(timeline).getByRole("button", { name: "Hide the request" }));
    expect(screen.queryByLabelText("Request sent to NetSuite")).not.toBeInTheDocument();
  });

  it("retries the failed delivery", async () => {
    const { user } = await openOrders();
    const deliveries = await screen.findByRole("list", { name: "Deliveries" });
    expect(deliveries).toHaveTextContent("503, 3 attempts · next 15:10");

    await user.click(screen.getByRole("button", { name: "Retry now for tech-solutions…/hooks" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Delivered to tech-solutions…/hooks.");
    expect(within(deliveries).getAllByText(/Delivered/)).toHaveLength(2);
    expect(screen.queryByRole("button", { name: /Retry now/ })).not.toBeInTheDocument();
  });

  it("resends the update and records it on the timeline", async () => {
    const { user } = await openOrders();
    await screen.findByRole("heading", { name: "CDW-PO-10422", level: 2 });
    await user.click(screen.getByRole("button", { name: "Resend update" }));
    expect(await screen.findByText('Update "Confirmed" sent again to 2 endpoints.')).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: 'Update "Confirmed" sent to reseller' })).toHaveLength(2);
  });

  it("downloads the PO file as CSV", async () => {
    const created: Blob[] = [];
    vi.stubGlobal(
      "URL",
      Object.assign(URL, {
        createObjectURL: vi.fn((blob: Blob) => {
          created.push(blob);
          return "blob:po";
        }),
        revokeObjectURL: vi.fn(),
      }),
    );
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);

    const { user } = await openOrders();
    await screen.findByRole("heading", { name: "CDW-PO-10422", level: 2 });
    await user.click(screen.getByRole("button", { name: "Download PO file" }));

    expect(click).toHaveBeenCalledOnce();
    expect(created).toHaveLength(1);
    const csv = await readBlob(created[0]!);
    expect(csv).toContain("PO number,Our order,Reseller,Line,Product,Reseller code,Quantity");
    expect(csv).toContain(
      "CDW-PO-10422,ord_b6cea829ac44,Summit Retail Partners,1,Northwind 14in laptop,7723410,25",
    );
  });
});
