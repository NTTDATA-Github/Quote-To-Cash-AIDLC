import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

/** Same shape as `FieldMappingPage.test.tsx`'s mock — the Connections box's "Fix something
 * for this connection" assistant now calls the real connection-override chat extraction
 * (BE-02), by GraphQL operation name. */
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

async function openConnection() {
  const user = userEvent.setup();
  renderApp("/setup/connections/sap-eu");
  const input = await screen.findByRole(
    "textbox",
    { name: "Describe the change for Northwind SAP, EU" },
    { timeout: 5000 },
  );
  return { user, input };
}

describe("Connections' assistant box (BE-02)", () => {
  it("understands a reasonably-phrased request and shows a real, structured proposal", async () => {
    mockGraphql({
      ProposeConnectionFieldOverride: {
        proposeConnectionFieldOverride: {
          change: {
            fieldKey: "f1",
            target: "ShippingCondition",
            oldTransform: "fixed",
            oldRule: { const: "00" },
            newTransform: "fixed",
            newRule: { const: "01" },
            why: "the message names 01 as the shipping condition",
            confidence: 92,
          },
          clarification: null,
          baseToken: null,
          overridesLiveChange: false,
          exampleChecks: [{ label: "Saved example ex1 still gives the expected result", passed: true }],
        },
      },
      ApplyConnectionFieldOverride: { applyConnectionFieldOverride: true },
    });
    const { user, input } = await openConnection();

    // No literal "send ... <value>" at the end, unlike the old keyword-list mock — a
    // reasonably-phrased request, not a trick of exact wording (AC1).
    await user.type(input, "SAP keeps rejecting orders here, the shipping condition should be 01");
    await user.click(screen.getByRole("button", { name: "Propose change" }));

    const proposal = await screen.findByRole("region", { name: "Proposed change" }, { timeout: 3000 });
    expect(within(proposal).getByText("ShippingCondition")).toBeInTheDocument();
    expect(within(proposal).getByText('always "01"')).toBeInTheDocument();
    expect(
      within(proposal).getByText(/Saved example ex1 still gives the expected result/),
    ).toBeInTheDocument();

    await user.click(within(proposal).getByRole("button", { name: "Add as a change for this connection" }));

    expect(
      await screen.findByText(
        "Saved as a draft for this connection. It waits for approval before orders use it.",
        {},
        { timeout: 3000 },
      ),
    ).toBeInTheDocument();
    // never mirrored into the fixture's own unrelated "ownChanges" list (judgment call)
    expect(screen.queryByText("Send 01 as ShippingCondition")).not.toBeInTheDocument();
  });

  it("asks a genuine clarifying question (not a rejection) when no value is named, then resolves once it's given", async () => {
    let proposeCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init: RequestInit) => {
        const body = JSON.parse(init.body as string) as { query: string; variables: { history: unknown[] } };
        const opName = /^\s*(?:mutation|query)\s+(\w+)/.exec(body.query)?.[1] ?? "";
        if (opName === "ProposeConnectionFieldOverride") {
          proposeCalls += 1;
          if (proposeCalls === 1) {
            expect(body.variables.history).toEqual([]);
            return {
              status: 200,
              json: () =>
                Promise.resolve({
                  data: {
                    proposeConnectionFieldOverride: {
                      change: null,
                      clarification: "What value should CostCenter use for this connection?",
                      baseToken: null,
                      overridesLiveChange: false,
                      exampleChecks: [],
                    },
                  },
                }),
            } as Response;
          }
          // the second turn must carry the first turn as history, so "1000" alone resolves
          expect(body.variables.history).toEqual([
            { role: "user", text: "SAP keeps rejecting orders with no cost center" },
            { role: "assistant", text: "What value should CostCenter use for this connection?" },
          ]);
          return {
            status: 200,
            json: () =>
              Promise.resolve({
                data: {
                  proposeConnectionFieldOverride: {
                    change: {
                      fieldKey: "f2",
                      target: "CostCenter",
                      oldTransform: "copy",
                      oldRule: { from: "subsidiary_code" },
                      newTransform: "fixed",
                      newRule: { const: "1000" },
                      why: "1000 is named as the value",
                      confidence: 90,
                    },
                    clarification: null,
                    baseToken: null,
                    overridesLiveChange: false,
                    exampleChecks: [],
                  },
                },
              }),
          } as Response;
        }
        throw new Error(`unmocked GraphQL operation: ${opName}`);
      }),
    );
    const { user, input } = await openConnection();

    await user.type(input, "SAP keeps rejecting orders with no cost center");
    await user.click(screen.getByRole("button", { name: "Propose change" }));

    const status = await screen.findByText(
      "What value should CostCenter use for this connection?",
      {},
      { timeout: 3000 },
    );
    expect(status).toHaveAttribute("role", "status");
    expect(screen.queryByRole("region", { name: "Proposed change" })).not.toBeInTheDocument();

    await user.clear(input);
    await user.type(input, "1000");
    await user.click(screen.getByRole("button", { name: "Propose change" }));

    const proposal = await screen.findByRole("region", { name: "Proposed change" }, { timeout: 3000 });
    expect(within(proposal).getByText("CostCenter")).toBeInTheDocument();
    expect(within(proposal).getByText('always "1000"')).toBeInTheDocument();
  });
});
