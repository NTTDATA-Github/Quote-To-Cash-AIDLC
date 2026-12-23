import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

describe("Errors and retries", () => {
  it("shows the rules, built-in ones and the retry schedule", async () => {
    renderApp("/setup/erp-types/sap-s4/errors");
    const table = await screen.findByRole("table", { name: "Error rules" });
    const rows = within(table).getAllByRole("row").slice(1);

    expect(rows[0]).toHaveTextContent("403 with x-csrf-token: Required");
    expect(rows[0]).toHaveTextContent("Get a new token, retry once");
    expect(rows[0]).toHaveTextContent("Built in");
    expect(rows[2]).toHaveTextContent('400, message contains "does not exist"');
    expect(rows.at(-1)).toHaveTextContent("Check SAP first, then decide");

    expect(screen.getByText("1, 5, 15, 30 minutes, then every hour")).toBeInTheDocument();
    expect(screen.getByText("24 hours, then it becomes a conflict")).toBeInTheDocument();
  });

  it("edits a rule's message on the draft", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4/errors");
    await user.click(await screen.findByRole("button", { name: "Edit rule: 401" }));

    const message = screen.getByRole("textbox", { name: /Resellers are told/ });
    await user.type(message, "Your supplier is not reachable right now.");
    await user.click(screen.getByRole("button", { name: "Save to draft" }));

    const table = await screen.findByRole("table", { name: "Error rules" });
    expect(await within(table).findByText('"Your supplier is not reachable right now."')).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Edit rule" })).not.toBeInTheDocument();
  });

  it("adds a rule before the built-in timeout rule and validates codes", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4/errors");
    await user.click(await screen.findByRole("button", { name: "Add rule" }));

    const codes = screen.getByRole("textbox", { name: /When SAP answers with/ });
    await user.type(codes, "4xx");
    await user.click(screen.getByRole("button", { name: "Save to draft" }));
    expect(await screen.findByText(/Use HTTP status codes like 400/)).toBeInTheDocument();

    await user.clear(codes);
    await user.type(codes, "422");
    await user.click(screen.getByRole("button", { name: "Save to draft" }));

    const table = await screen.findByRole("table", { name: "Error rules" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.at(-2)).toHaveTextContent("422");
    expect(rows.at(-1)).toHaveTextContent("Timeout after sending an order");
  });

  it("can't be edited on a live version", async () => {
    renderApp("/setup/erp-types/netsuite/errors");
    await screen.findByRole("table", { name: "Error rules" });
    expect(screen.queryByRole("button", { name: "Add rule" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Edit rule/ })).not.toBeInTheDocument();
    expect(screen.getByText(/v3 is live and read-only/)).toBeInTheDocument();
  });
});
