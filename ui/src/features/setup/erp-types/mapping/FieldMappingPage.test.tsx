import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

async function openMapping(url = "/setup/erp-types/sap-s4/mapping") {
  const user = userEvent.setup();
  renderApp(url);
  const list = await screen.findByRole("region", { name: "Fields" });
  return { user, list };
}

function fieldHeading() {
  return screen
    .getAllByRole("heading", { level: 2 })
    .find((h) => h.textContent !== "Ask about this mapping")!;
}

describe("Field mapping", () => {
  it("selects a different field from the list and updates the detail and chat context", async () => {
    const { user, list } = await openMapping();
    const rows = within(within(list).getByRole("list")).getAllByRole("button");
    const before = fieldHeading().textContent;
    const other = rows.find((r) => r.getAttribute("aria-current") !== "true")!;

    await user.click(other);

    const after = fieldHeading().textContent;
    expect(after).not.toBe(before);
    expect(screen.getByText(`Talking about: ${after}`)).toBeInTheDocument();
  });

  it("sends a message in the chat panel and shows the assistant's reply, with the open field for context", async () => {
    const { user } = await openMapping();
    const input = screen.getByRole("textbox", { name: "Describe a change" });
    const openField = fieldHeading().textContent;

    await user.type(input, "Use the price before discount instead");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(screen.getByText("Use the price before discount instead")).toBeInTheDocument();
    expect(input).toHaveValue("");
    expect(
      await screen.findByText(
        `Drafted from: "${openField}: Use the price before discount instead". Review the change on the JSON (advanced) tab before it goes into the draft.`,
      ),
    ).toBeInTheDocument();
  });

  it("is read-only on the live version", async () => {
    await openMapping("/setup/erp-types/sap-s4/mapping?version=1");
    expect(screen.getByRole("textbox", { name: "Describe a change" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(
      screen.getByText("This version is live and read-only. Pick the draft to ask for a change."),
    ).toBeInTheDocument();
  });
});
