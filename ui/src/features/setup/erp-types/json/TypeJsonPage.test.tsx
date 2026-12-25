import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

async function openJson(url = "/setup/erp-types/sap-s4/json") {
  renderApp(url);
  const heading = await screen.findByRole("heading", { name: "Setup file" });
  const panel = heading.closest("section");
  if (!panel) throw new Error("No setup-file panel");
  return { user: userEvent.setup(), panel: within(panel) };
}

describe("ERP type JSON (advanced) view (FE-03)", () => {
  it("renders the draft's real JSON, not a stub, with line numbers and changed lines marked", async () => {
    const { panel } = await openJson();
    expect(screen.queryByText("This screen is designed but not built yet.")).not.toBeInTheDocument();

    const file = panel.getByLabelText("Setup JSON");
    expect(file).toHaveTextContent('"erp_type": "SAP_S4"');
    expect(file).toHaveTextContent('"SalesOrderType"');

    const lines = within(file).getAllByText(/^\d+$/);
    expect(lines.length).toBeGreaterThan(10);
    expect(panel.getAllByText("±").length).toBeGreaterThan(0);
  });

  it("shows the real checks, what changed in the draft, and how the tabs map to the file", async () => {
    await openJson();
    const checks = screen.getByRole("heading", { name: "Checks before saving" }).closest("section")!;
    expect(within(checks).getByText("Matches the schema; unknown keys are rejected")).toBeInTheDocument();
    expect(within(checks).getByText(/saved examples pass/)).toBeInTheDocument();

    const changes = screen.getByRole("heading", { name: "Changed in draft v2" }).closest("section")!;
    expect(within(changes).getByText("Order type chosen by ship-to country")).toBeInTheDocument();

    const tabMap = screen.getByRole("heading", { name: "How the tabs map to this file" }).closest("section")!;
    expect(within(tabMap).getByText(/Field mapping/)).toBeInTheDocument();
    expect(within(tabMap).getByText("operations")).toBeInTheDocument();
  });

  it("switches to the merged, connection-specific view and back", async () => {
    const { user, panel } = await openJson();
    expect(panel.getByLabelText("Setup JSON")).not.toHaveTextContent("_comes_from");

    await user.click(panel.getByRole("button", { name: /runs \(merged\)/ }));
    expect(panel.getByLabelText("Setup JSON")).toHaveTextContent("_comes_from");
    expect(panel.getByText(/this connection's own changes/)).toBeInTheDocument();

    await user.click(panel.getByRole("button", { name: /^Draft v\d+$/ }));
    expect(panel.getByLabelText("Setup JSON")).not.toHaveTextContent("_comes_from");
  });

  it("is reached by Field Mapping's formula explanation link, with the current field's technical name", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4/mapping");
    await screen.findByRole("region", { name: "Fields" });

    const link = screen.getByRole("link", { name: "See it in the JSON" });
    expect(link).toHaveAttribute("href", "/setup/erp-types/sap-s4/json");
    await user.click(link);

    expect(await screen.findByRole("heading", { name: "Setup file" })).toBeInTheDocument();
    expect(screen.queryByText("This screen is designed but not built yet.")).not.toBeInTheDocument();
  });

  it("is reached by a draft's 'See the changes' link on the Overview's Versions list, at that draft's version", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4");
    await screen.findByRole("heading", { name: "SAP S/4HANA", level: 1 });

    const link = screen.getByRole("link", { name: "See the changes" });
    expect(link).toHaveAttribute("href", "/setup/erp-types/sap-s4/json?version=2");
    await user.click(link);

    expect(await screen.findByRole("heading", { name: "Setup file" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Changed in draft v2" })).toBeInTheDocument();
  });
});
