import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

describe("ERP types list", () => {
  it("shows each type with its live version, what is waiting and its connections", async () => {
    renderApp("/setup/erp-types");

    const table = await screen.findByRole("table", { name: "ERP types" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(4);

    const sap = within(rows[0]!);
    expect(sap.getByRole("link", { name: "SAP S/4HANA" })).toBeInTheDocument();
    expect(sap.getByText("v1 since 4 Mar")).toBeInTheDocument();
    expect(sap.getByText("Draft v2 for approval")).toBeInTheDocument();
    expect(sap.getByText("2 connections")).toBeInTheDocument();

    const dynamics = within(rows[3]!);
    expect(dynamics.getByText("Not live")).toBeInTheDocument();
    expect(dynamics.getByText("Assistant draft, 3 to check")).toBeInTheDocument();
    expect(dynamics.getByRole("link", { name: "Review Microsoft Dynamics 365" })).toHaveAttribute(
      "href",
      "/setup/erp-types/new",
    );
  });

  it("badges carry a glyph as well as a word", async () => {
    renderApp("/setup/erp-types");
    const badge = await screen.findByText("Draft v2 for approval");
    expect(badge).toHaveTextContent("◐");
  });

  it("marks Setup and the ERP types tab as current", async () => {
    renderApp("/setup/erp-types");
    await screen.findByRole("table", { name: "ERP types" });
    const setupNav = screen.getByRole("navigation", { name: "Setup" });
    expect(within(setupNav).getByRole("link", { name: "ERP types" })).toHaveAttribute("aria-current", "page");
    const main = screen.getByRole("navigation", { name: "Main" });
    expect(within(main).getByRole("link", { name: "Setup" })).toHaveAttribute("data-status", "active");
  });
});

describe("ERP type overview", () => {
  it("opens from the list and shows connections and versions", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types");
    await user.click(await screen.findByRole("link", { name: "Open SAP S/4HANA" }));

    expect(await screen.findByRole("heading", { level: 1, name: "SAP S/4HANA" })).toBeInTheDocument();
    expect(screen.getByText("v1 live")).toBeInTheDocument();
    expect(screen.getByText("Draft v2 waiting for approval")).toBeInTheDocument();

    const connections = screen.getByRole("table", { name: "Connections using it" });
    expect(within(connections).getByText("v1 + 3 of its own changes")).toBeInTheDocument();
    expect(within(connections).getByText("Can't sign in")).toBeInTheDocument();

    expect(screen.getByText("14 of 14 tests pass")).toBeInTheDocument();
    expect(screen.getByText(/approved by Ravi M\./)).toBeInTheDocument();
  });

  it("drafts a change with the assistant on the draft version", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4");
    const input = await screen.findByRole("textbox", { name: "Describe a change" });
    const button = screen.getByRole("button", { name: "Draft it" });
    expect(button).toBeDisabled();

    await user.type(input, "Cut PO numbers to 20 characters");
    await user.click(button);

    expect(await screen.findByText(/Drafted from: "Cut PO numbers to 20 characters"/)).toBeInTheDocument();
  });

  it("makes the live version read-only", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4");
    await user.selectOptions(await screen.findByRole("combobox", { name: "Version" }), "1");

    expect(await screen.findByText(/v1 is live and read-only/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Describe a change" })).toBeDisabled();
  });

  it("explains when an ERP type doesn't exist", async () => {
    renderApp("/setup/erp-types/unknown");
    expect(await screen.findByRole("alert")).toHaveTextContent("ERP type was not found.");
  });
});
