import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/renderApp";

function fieldHeading() {
  return screen
    .getAllByRole("heading", { level: 2 })
    .find((h) => h.textContent !== "Ask about this mapping")!;
}

/** The field detail pane only — several samples (e.g. "TG11-LAP14") show up twice inside
 * it once a source is picked (the chosen chip and the live preview), so length-2 is the
 * expected, not accidental, result for those. */
function detailPane() {
  const section = fieldHeading().closest("section");
  if (!section) throw new Error("No field detail section");
  return within(section);
}

/** Opens Field mapping on the "read" direction and selects the unmapped "Tracking number"
 * field — the exact field FE-01 is about — by searching for it rather than through the
 * "Not filled yet" filter: saving gives it a transform, which would otherwise drop it out
 * of that filter's own results (FE-15) and leave nothing selected. */
async function openUnsetField() {
  const user = userEvent.setup();
  renderApp("/setup/erp-types/sap-s4/mapping");
  const list = await screen.findByRole("region", { name: "Fields" });
  await user.type(within(list).getByRole("textbox", { name: "Search fields" }), "Tracking number");
  await user.click(within(within(list).getByRole("list")).getByRole("button", { name: /Tracking number/ }));
  expect(fieldHeading().textContent).toBe("Tracking number");
  return { user };
}

describe("Field mapping source picker (FE-01)", () => {
  it("has no picker, dropdown or clickable chip for an unmapped field before a method is chosen", async () => {
    await openUnsetField();
    expect(detailPane().getByText("No SAP field chosen yet.")).toBeInTheDocument();
    expect(screen.queryByRole("searchbox", { name: "Search SAP fields" })).not.toBeInTheDocument();
    expect(detailPane().queryByRole("button", { name: "Material" })).not.toBeInTheDocument();
  });

  it("shows a searchable field picker once Copy is chosen with no source yet, and updates Made from and the preview", async () => {
    const { user } = await openUnsetField();

    await user.click(detailPane().getByRole("button", { name: "Copy" }));
    const search = await screen.findByRole("searchbox", { name: "Search SAP fields" });
    expect(detailPane().getByText("Resellers see no tracking number")).toBeInTheDocument();

    await user.type(search, "mater");
    const option = detailPane().getByRole("button", { name: /Material/ });
    expect(option).toHaveTextContent("TG11-LAP14");
    await user.click(option);

    expect(screen.queryByRole("searchbox", { name: "Search SAP fields" })).not.toBeInTheDocument();
    expect(detailPane().getByText("Material")).toBeInTheDocument();
    // The chosen chip and the live sample-result preview both now show it.
    expect(detailPane().getAllByText("TG11-LAP14")).toHaveLength(2);
    expect(detailPane().queryByText("No SAP field chosen yet.")).not.toBeInTheDocument();
  });

  it("shows a picker for Look up and Translate too, filters by sample value, and can be cancelled back", async () => {
    const { user } = await openUnsetField();

    await user.click(detailPane().getByRole("button", { name: "Look up" }));
    await user.type(screen.getByRole("searchbox", { name: "Search SAP fields" }), "80000456");
    expect(detailPane().getByRole("button", { name: /DeliveryDocument/ })).toBeInTheDocument();
    expect(detailPane().queryByRole("button", { name: /Material/ })).not.toBeInTheDocument();

    await user.click(detailPane().getByRole("button", { name: /DeliveryDocument/ }));
    await user.click(detailPane().getByRole("button", { name: "Change" }));
    expect(await screen.findByRole("searchbox", { name: "Search SAP fields" })).toBeInTheDocument();
    await user.click(detailPane().getByRole("button", { name: "Cancel" }));
    expect(detailPane().getByText("DeliveryDocument")).toBeInTheDocument();
  });

  it("discards an in-progress pick back to no source chosen", async () => {
    const { user } = await openUnsetField();

    await user.click(detailPane().getByRole("button", { name: "Copy" }));
    await user.type(screen.getByRole("searchbox", { name: "Search SAP fields" }), "Material");
    await user.click(detailPane().getByRole("button", { name: /Material/ }));
    expect(detailPane().getByRole("button", { name: "Discard changes" })).toBeEnabled();

    await user.click(detailPane().getByRole("button", { name: "Discard changes" }));
    expect(detailPane().getByText("No SAP field chosen yet.")).toBeInTheDocument();
    expect(detailPane().getByRole("button", { name: "Save field to draft" })).toBeDisabled();
  });

  it("saves the picked source to the draft, kept selected once the save completes", async () => {
    const { user } = await openUnsetField();

    await user.click(detailPane().getByRole("button", { name: "Copy" }));
    await user.type(screen.getByRole("searchbox", { name: "Search SAP fields" }), "Material");
    await user.click(detailPane().getByRole("button", { name: /Material/ }));

    const save = detailPane().getByRole("button", { name: "Save field to draft" });
    expect(save).toBeEnabled();
    await user.click(save);

    expect(await screen.findByText(/Saved to draft/)).toBeInTheDocument();
    expect(detailPane().getByText("Material")).toBeInTheDocument();
    expect(detailPane().getAllByText("TG11-LAP14")).toHaveLength(2);
    expect(screen.queryByRole("searchbox", { name: "Search SAP fields" })).not.toBeInTheDocument();
  });
});
