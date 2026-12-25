import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

describe("Search or ask box (FE-06)", () => {
  it("finds an order by its number and navigates to it on Enter", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/conflicts");
    const box = await screen.findByRole("combobox", { name: "Search or ask" });

    await user.type(box, "CDW-PO-10422");
    await screen.findByRole("option", { name: /CDW-PO-10422/ });
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/orders/ord_b6cea829ac44");
    });
  });

  it("finds a connection by name and navigates to it", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/conflicts");
    const box = await screen.findByRole("combobox", { name: "Search or ask" });

    await user.type(box, "Northwind SAP");
    const option = await screen.findByRole("option", { name: /Northwind SAP, EU/ });
    await user.click(option);

    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/setup/connections/sap-eu");
    });
  });

  it("shows an honest empty state for an unknown query", async () => {
    const user = userEvent.setup();
    renderApp("/conflicts");
    const box = await screen.findByRole("combobox", { name: "Search or ask" });

    await user.type(box, "zzz-nothing-matches-this-xyz");

    expect(await screen.findByText(/No matches for/)).toBeInTheDocument();
  });

  it("focuses the box on Ctrl+K from anywhere on the page", async () => {
    const user = userEvent.setup();
    renderApp("/conflicts");
    const box = await screen.findByRole("combobox", { name: "Search or ask" });
    expect(box).not.toHaveFocus();

    await user.keyboard("{Control>}k{/Control}");

    expect(box).toHaveFocus();
  });
});
