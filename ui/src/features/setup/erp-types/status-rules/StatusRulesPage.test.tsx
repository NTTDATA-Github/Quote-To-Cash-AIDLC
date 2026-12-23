import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

async function openStatusRules(url = "/setup/erp-types/sap-s4/status") {
  const user = userEvent.setup();
  renderApp(url);
  const list = await screen.findByRole("region", { name: "Rules in order" });
  return { user, list };
}

describe("Status rules", () => {
  it("lists the rules in order and selects the first", async () => {
    const { list } = await openStatusRules();
    const rules = within(list).getAllByRole("button", { name: /Cancelled|Fully invoiced|Accepted/ });
    expect(rules.map((r) => r.textContent)).toEqual([
      expect.stringContaining("Cancelled"),
      expect.stringContaining("Fully invoiced"),
      expect.stringContaining("Accepted"),
    ]);
    expect(rules[0]).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("heading", { name: "Rule 1: Cancelled" })).toBeInTheDocument();
  });

  it("puts a connection's own rule first when that connection is picked", async () => {
    const { user, list } = await openStatusRules();
    await user.selectOptions(within(list).getByRole("combobox", { name: "Rules for" }), "sap-eu");

    // The list is rebuilt for the new rule set, so look it up again.
    const first = await screen.findByRole("button", { name: /On hold/ });
    expect(first).toHaveTextContent("Northwind SAP, EU only");
    expect(first).toHaveTextContent("No change");
  });

  it("shows which rule wins for typed values", async () => {
    const { user } = await openStatusRules();
    const trace = await screen.findByRole("list", { name: "How the rules were checked" });
    expect(within(trace).getByText("✓ matches, wins").closest("li")).toHaveTextContent("Accepted");

    const rejection = screen.getByRole("textbox", { name: "OverallSDDocumentRejectionSts" });
    await user.type(rejection, "C");

    expect(await within(trace).findByText("Cancelled")).toBeInTheDocument();
    expect(screen.getByText(/Rule 1: Every line rejected/)).toBeInTheDocument();
  });

  it("edits a draft rule and saves it", async () => {
    const { user, list } = await openStatusRules();
    await user.click(within(list).getByRole("button", { name: /Accepted/ }));

    await user.click(screen.getByRole("button", { name: "Remove group" }));
    expect(within(list).getByRole("button", { name: /Accepted/ })).toHaveTextContent(
      "When Process status is any of A, B, C",
    );
    expect(screen.getByText("You have changes that aren't saved to the draft yet.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save to draft" }));
    expect(await screen.findByText("Changes are saved to the draft.")).toBeInTheDocument();
  });

  it("adds a condition to a rule", async () => {
    const { user, list } = await openStatusRules();
    const editor = screen.getByRole("region", { name: "Rule 1: Cancelled" });
    const add = within(editor).getAllByRole("button", { name: "+ Condition" })[0]!;

    await user.selectOptions(within(editor).getAllByRole("combobox", { name: "Field" })[0]!, "billing");
    await user.type(within(editor).getAllByRole("textbox", { name: "Values, separated by commas" })[0]!, "C");
    await user.click(add);

    expect(within(list).getByRole("button", { name: /Cancelled/ })).toHaveTextContent(
      "Rejection status is any of C and Billing status is any of C",
    );
  });

  it("is read-only on the live version", async () => {
    await openStatusRules("/setup/erp-types/sap-s4/status?version=1");
    expect(screen.queryByRole("button", { name: "+ Add rule" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save to draft" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remove condition/ })).not.toBeInTheDocument();
  });
});
