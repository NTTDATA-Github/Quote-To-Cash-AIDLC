import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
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

/** Stubs the chat panel's real GraphQL calls (BE-13) — `ProposeFieldMappingChange`,
 * `ApplyFieldMappingChatChange` — by the operation name in the query text, same shape
 * `graphqlRequest` expects back from `fetch`. */
function mockGraphql(responses: Record<string, unknown>) {
  const fetchMock = vi.fn((_url: string, init: RequestInit) => {
    const body = JSON.parse(init.body as string) as { query: string };
    const opName = /^\s*(?:mutation|query)\s+(\w+)/.exec(body.query)?.[1] ?? "";
    if (!(opName in responses)) {
      throw new Error(`unmocked GraphQL operation: ${opName}`);
    }
    return { status: 200, json: () => Promise.resolve({ data: responses[opName] }) } as Response;
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

/** The GraphQL variables sent with the most recent call whose query names `opName`. */
function lastVariables(fetchMock: ReturnType<typeof mockGraphql>, opName: string): Record<string, unknown> {
  const call = fetchMock.mock.calls.findLast(([, init]) =>
    (init.body as string).includes(`mutation ${opName}`),
  );
  return (JSON.parse(call![1].body as string) as { variables: Record<string, unknown> }).variables;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Field mapping", () => {
  it("selects a different field from the list and updates the detail and chat context", async () => {
    const { user, list } = await openMapping();
    const rows = within(within(list).getByRole("list")).getAllByRole("button");
    const before = fieldHeading().textContent;
    const other = rows.find((r) => r.getAttribute("aria-current") !== "true")!;

    await user.click(other);

    const after = fieldHeading().textContent;
    expect(after).not.toBe(before);
    expect(
      screen.getByText(
        `Talking about: ${after}. A change here applies to every SAP connection, never just one.`,
      ),
    ).toBeInTheDocument();
  });

  it("sends a message, shows a structured proposal (never free text), and accepts it", async () => {
    const fetchMock = mockGraphql({
      ProposeFieldMappingChange: {
        proposeFieldMappingChange: {
          change: {
            fieldId: "f1",
            target: "Unit price",
            oldTransform: "copy",
            oldRule: { from: "list_price" },
            newTransform: "fixed",
            newRule: { const: "99.00" },
            why: "the message asks for a fixed price",
            confidence: 91,
          },
          clarification: null,
          baseVersion: 1,
        },
      },
      ApplyFieldMappingChatChange: {
        applyFieldMappingChatChange: { saved: true, view: { version: 2 } },
      },
    });
    const { user } = await openMapping();
    const input = screen.getByRole("textbox", { name: "Describe a change" });

    await user.type(input, "use a fixed 99.00 for the unit price");
    await user.click(screen.getByRole("button", { name: "Send" }));

    // BE-29: the open field's real id goes as a GraphQL variable, not just a text prefix.
    expect(lastVariables(fetchMock, "ProposeFieldMappingChange").fieldId).toBe("sap-r-price");
    expect(screen.getByText("use a fixed 99.00 for the unit price")).toBeInTheDocument();
    expect(input).toHaveValue("");
    // never a free-text echo, and no more JSON-tab redirect
    expect(screen.queryByText(/Drafted from:/)).not.toBeInTheDocument();
    expect(screen.queryByText(/JSON \(advanced\) tab/)).not.toBeInTheDocument();

    const proposal = await screen.findByRole("region", { name: "Proposed change" });
    expect(within(proposal).getByText("Unit price")).toBeInTheDocument();
    expect(within(proposal).getByText('copy from "list_price"')).toBeInTheDocument();
    expect(within(proposal).getByText('always "99.00"')).toBeInTheDocument();

    await user.click(within(proposal).getByRole("button", { name: "Add to the draft" }));

    expect(await screen.findByText(/Saved "Unit price" to the draft/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Proposed change" })).not.toBeInTheDocument();
  });

  it("shows a clarifying question, not a fabricated change, when the assistant can't resolve the message", async () => {
    mockGraphql({
      ProposeFieldMappingChange: {
        proposeFieldMappingChange: {
          change: null,
          clarification: "I can't tell which field you mean — could you name it?",
        },
      },
    });
    const { user } = await openMapping();
    const input = screen.getByRole("textbox", { name: "Describe a change" });

    await user.type(input, "make it better somehow");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(
      await screen.findByText("I can't tell which field you mean — could you name it?"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Proposed change" })).not.toBeInTheDocument();
  });

  it("drops a stale selection when the Show filter narrows the list past it (FE-15)", async () => {
    const { user, list } = await openMapping();
    const unitPrice = within(within(list).getByRole("list"))
      .getAllByRole("button")
      .find((r) => r.textContent?.includes("Unit price"))!;
    await user.click(unitPrice);
    expect(fieldHeading().textContent).toBe("Unit price");

    const showGroup = within(list).getByRole("group", { name: "Show" });
    await user.click(within(showGroup).getByRole("button", { name: /Not filled yet/ }));

    // The filtered list no longer contains "Unit price"; the detail pane must not
    // keep showing it, and must fall back to the one field the filter does show.
    expect(fieldHeading().textContent).not.toBe("Unit price");
    expect(fieldHeading().textContent).toBe("Tracking number");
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
