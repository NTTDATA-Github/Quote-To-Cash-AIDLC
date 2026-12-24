import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

describe("ERP connections (FE-02, FE-07)", () => {
  it("only marks the layout as a single-connection view, with a back link, when a connection is selected", async () => {
    renderApp("/setup/connections");
    const heading = await screen.findByRole("heading", { name: "Northwind SAP, EU", level: 2 });
    const layout = heading.closest('[class*="layout"]');
    expect(layout).not.toHaveClass(/selected/);
    expect(screen.queryByRole("link", { name: /Back to ERP connections/ })).not.toBeInTheDocument();
  });

  it("marks the layout as a single-connection view and shows a working back link at mobile width", async () => {
    renderApp("/setup/connections/sap-us");
    const heading = await screen.findByRole("heading", { name: "Northwind SAP, US", level: 2 });
    const layout = heading.closest('[class*="layout"]');
    expect(layout).toHaveClass(/selected/);

    const back = screen.getByRole("link", { name: /Back to ERP connections/ });
    expect(back).toHaveAttribute("href", "/setup/connections");
  });

  it("surfaces an Update sign-in button directly on the failing Sign-in check card", async () => {
    const user = userEvent.setup();
    renderApp("/setup/connections/sap-us");
    await screen.findByRole("heading", { name: "Northwind SAP, US", level: 2 });

    const checks = screen.getByRole("list", { name: "Checks" });
    const signInCard = within(checks).getByText("Sign-in").closest("li");
    if (!signInCard) throw new Error("No sign-in check card");
    expect(within(signInCard).getByText("Failing")).toBeInTheDocument();

    const fix = within(signInCard).getByRole("button", { name: "Update sign-in" });
    await user.click(fix);

    const dialog = await screen.findByRole("dialog", { name: "Update sign-in" });
    expect(dialog).toHaveTextContent("Replace the secret Northwind SAP, US uses to sign in to SAP.");
  });

  it("does not show an Update sign-in button on a passing Sign-in check", async () => {
    renderApp("/setup/connections/sap-eu");
    await screen.findByRole("heading", { name: "Northwind SAP, EU", level: 2 });

    const checks = screen.getByRole("list", { name: "Checks" });
    const signInCard = within(checks).getByText("Sign-in").closest("li");
    if (!signInCard) throw new Error("No sign-in check card");
    expect(within(signInCard).queryByRole("button", { name: "Update sign-in" })).not.toBeInTheDocument();
  });
});
