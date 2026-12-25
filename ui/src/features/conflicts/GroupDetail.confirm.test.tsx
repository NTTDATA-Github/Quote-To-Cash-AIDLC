import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

async function openGroup(groupId: string) {
  const user = userEvent.setup();
  renderApp(`/conflicts?group=${groupId}`);
  await screen.findByRole("heading", { name: "Conflicts", level: 1 });
  const panel = await screen.findByRole("complementary");
  return { user, panel };
}

describe("Bulk resolve confirmation", () => {
  it("asks to confirm above the order-count threshold, naming the count and that it can't be undone", async () => {
    const { user, panel } = await openGroup("sku");
    await user.click(within(panel).getByRole("button", { name: "Retry 128 orders" }));

    const dialog = await screen.findByRole("dialog", { name: "Retry 128 orders?" });
    expect(dialog).toHaveTextContent("128 orders");
    expect(dialog).toHaveTextContent("can't be undone");
    // The underlying form hasn't resolved anything yet.
    expect(within(panel).queryByRole("status")).not.toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Retry 128 orders" }));
    const status = await within(panel).findByRole("status");
    expect(status).toHaveTextContent("Resolved: It now exists in NetSuite, retry all 128.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("lets you back out of a bulk resolve without resolving anything", async () => {
    const { user, panel } = await openGroup("hold");
    await user.click(within(panel).getByRole("radio", { name: /Cancel both orders/ }));
    await user.click(within(panel).getByRole("button", { name: "Cancel 2 orders" }));

    const dialog = await screen.findByRole("dialog", { name: "Cancel 2 orders?" });
    await user.click(within(dialog).getByRole("button", { name: "Keep reviewing" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(within(panel).queryByRole("status")).not.toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Cancel 2 orders" })).toBeInTheDocument();
  });

  it("resolves a single order immediately, with no confirm dialog", async () => {
    const { user, panel } = await openGroup("odoo");
    await user.click(within(panel).getByRole("radio", { name: /Cancel the order/ }));
    await user.click(within(panel).getByRole("button", { name: "Cancel 1 order" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const status = await within(panel).findByRole("status");
    expect(status).toHaveTextContent("Resolved: Cancel the order.");
  });
});
