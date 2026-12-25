import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

function draftReply(overrides: Record<string, unknown> = {}) {
  return {
    draftId: "d1",
    typeId: "sap-s4",
    reachedStep: 5,
    name: "Northwind",
    address: "https://erp.example.com",
    environment: "sandbox",
    signIn: { method: "password", loginUrl: "", appId: "integration-user", secretExpiresOn: null },
    secretInfo: { savedAt: "2026-12-01T00:00:00Z", savedBy: "a.rao", last4: "91fa" },
    subsidiaries: [],
    mapping: "standard",
    ...overrides,
  };
}

/** Same shape as `ErpTypeOverviewPage.test.tsx`'s mock — the wizard's own Field Mapping
 * step surfaces the exact same real chat panel (BE-13), so it is the same GraphQL calls,
 * plus the wizard's own draft-loading and draft-saving operations. */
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

describe("Wizard Field Mapping step's assistant panel (FE-21)", () => {
  it("surfaces the real mapping chat panel without leaving the wizard, and a proposal works", async () => {
    mockGraphql({
      ConnectionDraft: { connectionDraft: draftReply() },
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
    renderApp("/setup/connections/new?step=5&draftId=d1");

    expect(
      await screen.findByText("Field mapping for this connection", {}, { timeout: 5000 }),
    ).toBeInTheDocument();
    const input = await screen.findByRole("textbox", { name: "Describe a change" }, { timeout: 5000 });

    await user.type(input, "use a fixed value of EU for the sales region");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const proposal = await screen.findByRole("region", { name: "Proposed change" });
    expect(within(proposal).getByText("Sales region")).toBeInTheDocument();

    await user.click(within(proposal).getByRole("button", { name: "Add to the draft" }));
    expect(await screen.findByText(/Saved "Sales region" to the draft/)).toBeInTheDocument();
  });

  it("leaves the step's own mapping choice and Continue gating unaffected", async () => {
    let savedPatch: unknown;
    mockGraphql({
      ConnectionDraft: { connectionDraft: draftReply() },
      SaveConnectionDraft: { saveConnectionDraft: draftReply({ reachedStep: 6 }) },
    });
    const fetchMock = vi.mocked(fetch);
    const user = userEvent.setup();
    renderApp("/setup/connections/new?step=5&draftId=d1");

    await screen.findByText("Field mapping for this connection", {}, { timeout: 5000 });
    // The chat panel loads independently; the form's own radio group still works.
    const group = screen.getByRole("group", { name: "Field mapping" });
    expect(within(group).getByText(/Follow the SAP standard mapping/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Continue" }));

    await vi.waitFor(() => {
      const call = fetchMock.mock.calls.find((c) => {
        const body = JSON.parse(c[1]!.body as string) as { query: string };
        return /mutation\s+SaveConnectionDraft/.test(body.query);
      });
      expect(call).toBeDefined();
      savedPatch = JSON.parse(call![1]!.body as string);
    });
    expect((savedPatch as { variables: { patch: { mapping: string } } }).variables.patch.mapping).toBe(
      "standard",
    );
  });
});
