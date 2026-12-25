import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

describe("TopBar mobile nav menu (PL-06)", () => {
  it("opens a menu listing every primary link and Setup's sub-navigation", async () => {
    const user = userEvent.setup();
    renderApp("/conflicts");
    const trigger = await screen.findByRole("button", { name: "Open navigation menu" });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await user.click(trigger);

    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const dialog = await screen.findByRole("dialog", { name: "Menu" });
    expect(within(dialog).getByRole("link", { name: /Conflicts/ })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Orders" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Setup" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "ERP types" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "ERP connections" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Subsidiaries" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Resellers" })).toBeInTheDocument();
  });

  it("closes the menu and navigates when a link inside it is clicked", async () => {
    const user = userEvent.setup();
    const { router } = renderApp("/conflicts");
    const trigger = await screen.findByRole("button", { name: "Open navigation menu" });

    await user.click(trigger);
    const dialog = await screen.findByRole("dialog", { name: "Menu" });
    await user.click(within(dialog).getByRole("link", { name: "Orders" }));

    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/orders");
    });
    expect(screen.queryByRole("dialog", { name: "Menu" })).not.toBeInTheDocument();
  });

  it("closes the menu from its close button", async () => {
    const user = userEvent.setup();
    renderApp("/conflicts");
    const trigger = await screen.findByRole("button", { name: "Open navigation menu" });

    await user.click(trigger);
    await screen.findByRole("dialog", { name: "Menu" });
    await user.click(screen.getByRole("button", { name: "Close" }));

    expect(screen.queryByRole("dialog", { name: "Menu" })).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });

  it("keeps search and profile controls reachable alongside the menu trigger", async () => {
    renderApp("/conflicts");
    expect(await screen.findByRole("button", { name: "Open navigation menu" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Search or ask" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Profile menu/ })).toBeInTheDocument();
  });
});
