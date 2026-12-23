import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

/** Same shape as `FieldMappingPage.test.tsx`'s mock — Overview's "Describe a change" box
 * reuses the Field Mapping chat panel (BE-02), so it is the same real GraphQL calls. */
function mockGraphql(responses: Record<string, unknown>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) => {
      const body = JSON.parse(init.body as string) as { query: string };
      const opName = /^\s*(?:mutation|query)\s+(\w+)/.exec(body.query)?.[1] ?? "";
      if (!(opName in responses)) {
        throw new Error(`unmocked GraphQL operation: ${opName}`);
      }
      return { status: 200, json: () => Promise.resolve({ data: responses[opName] }) } as Response;
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ERP type Overview's assistant box (BE-02)", () => {
  it("produces a structured proposal, never a free-text echo or a JSON-tab redirect", async () => {
    mockGraphql({
      ProposeFieldMappingChange: {
        proposeFieldMappingChange: {
          change: {
            fieldId: "f1",
            target: "Sales region",
            oldTransform: "fixed",
            oldRule: { const: "US" },
            newTransform: "fixed",
            newRule: { const: "EU" },
            why: "the message names EU as the fixed value",
            confidence: 93,
          },
          clarification: null,
          baseVersion: 2,
        },
      },
      ApplyFieldMappingChatChange: {
        applyFieldMappingChatChange: { saved: true, view: { version: 3 } },
      },
    });
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4");
    const input = await screen.findByRole("textbox", { name: "Describe a change" }, { timeout: 5000 });

    await user.type(input, "use a fixed value of EU for the sales region");
    await user.click(screen.getByRole("button", { name: "Send" }));

    // never the old fake: no free-text echo, no JSON-tab redirect
    expect(screen.queryByText(/Drafted from:/)).not.toBeInTheDocument();
    expect(screen.queryByText(/JSON \(advanced\) tab/)).not.toBeInTheDocument();

    const proposal = await screen.findByRole("region", { name: "Proposed change" });
    expect(within(proposal).getByText("Sales region")).toBeInTheDocument();
    expect(within(proposal).getByText('always "EU"')).toBeInTheDocument();

    await user.click(within(proposal).getByRole("button", { name: "Add to the draft" }));

    expect(await screen.findByText(/Saved "Sales region" to the draft/)).toBeInTheDocument();
  });

  it("asks a clarifying question instead of fabricating a proposal", async () => {
    mockGraphql({
      ProposeFieldMappingChange: {
        proposeFieldMappingChange: {
          change: null,
          clarification: "This edits every SAP connection — did you mean to limit it to one?",
          baseVersion: 2,
        },
      },
    });
    const user = userEvent.setup();
    renderApp("/setup/erp-types/sap-s4");
    const input = await screen.findByRole("textbox", { name: "Describe a change" }, { timeout: 5000 });

    await user.type(input, "cut PO numbers to 20 characters for EU");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(
      await screen.findByText("This edits every SAP connection — did you mean to limit it to one?"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Proposed change" })).not.toBeInTheDocument();
  });

  it("is read-only on the live version", async () => {
    renderApp("/setup/erp-types/sap-s4?version=1");
    expect(
      await screen.findByRole("textbox", { name: "Describe a change" }, { timeout: 5000 }),
    ).toBeDisabled();
  });
});
