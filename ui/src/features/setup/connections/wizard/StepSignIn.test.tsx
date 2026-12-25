import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

function draftReply(overrides: Record<string, unknown> = {}) {
  return {
    draftId: "d1",
    typeId: "sap-s4",
    reachedStep: 3,
    name: "Northwind",
    address: "https://erp.example.com",
    environment: "sandbox",
    signIn: { method: "password", loginUrl: "", appId: "", secretExpiresOn: null },
    secretInfo: null,
    subsidiaries: [],
    mapping: "standard",
    ...overrides,
  };
}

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

describe("Wizard Sign-in step's assistant entry point (FE-21)", () => {
  it("shows the dismissible sign-in help box beside the form, naming the chosen ERP", async () => {
    mockGraphql({ ConnectionDraft: { connectionDraft: draftReply() } });
    const user = userEvent.setup();
    renderApp("/setup/connections/new?step=3&draftId=d1");

    const toggle = await screen.findByText("Sign-in questions?", {}, { timeout: 5000 });
    expect(screen.getByText(/Fixed reference answers/)).not.toBeVisible();

    await user.click(toggle);
    expect(screen.getByText(/A dedicated integration user's username and password for SAP/)).toBeVisible();
  });

  it("leaves the step's own sign-in validation untouched", async () => {
    mockGraphql({ ConnectionDraft: { connectionDraft: draftReply() } });
    const user = userEvent.setup();
    renderApp("/setup/connections/new?step=3&draftId=d1");

    await screen.findByText("Sign-in questions?", {}, { timeout: 5000 });
    await user.click(screen.getByRole("button", { name: "Save and test sign-in" }));

    expect(await screen.findByText("A secret has at least 8 characters.")).toBeInTheDocument();
  });
});
