import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/renderApp";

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

describe("Add ERP type with the assistant (FE-08)", () => {
  it("is reached from the ERP types page's own call to action, not a stub", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types");

    await user.click(await screen.findByRole("link", { name: "Add ERP type with the assistant" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Microsoft Dynamics 365" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("This screen is designed but not built yet.")).not.toBeInTheDocument();
  });

  it("is reached from the Dynamics 365 row's Review action", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types");

    await user.click(await screen.findByRole("link", { name: "Review Microsoft Dynamics 365" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Microsoft Dynamics 365" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Drafted by the assistant")).toBeInTheDocument();
  });

  it('is reached from the Connect wizard\'s "Not in the list?" link', async () => {
    const user = userEvent.setup();
    renderApp("/setup/connections/new");

    await user.click(await screen.findByRole("link", { name: /Not in the list\?/ }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Microsoft Dynamics 365" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("This screen is designed but not built yet.")).not.toBeInTheDocument();
  });

  it("renders the review items with their check and no-check states", async () => {
    renderApp("/setup/erp-types/new");

    const list = await screen.findByRole("list", { name: "What the assistant worked out" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(6);

    expect(within(list).getByText("How we sign in")).toBeInTheDocument();
    expect(within(list).getAllByText("Sure")).toHaveLength(3);
    expect(within(list).getAllByText("Please check")).toHaveLength(3);
    expect(screen.getByText("3 things to check")).toBeInTheDocument();

    const dupesItem = within(list).getByText("How we avoid sending an order twice").closest("li")!;
    expect(within(dupesItem).getByText(/External document no\./)).toBeInTheDocument();
  });

  it('resolves a check with "Looks right" and updates the progress count', async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/new");

    const list = await screen.findByRole("list", { name: "What the assistant worked out" });
    const dupesItem = within(list).getByText("How we avoid sending an order twice").closest("li")!;

    await user.click(within(dupesItem).getByRole("button", { name: "Looks right" }));

    expect(within(dupesItem).getByText("Checked")).toBeInTheDocument();
    expect(screen.getByText("2 things to check")).toBeInTheDocument();
  });

  it("reveals the source behind a flagged item on request", async () => {
    const user = userEvent.setup();
    renderApp("/setup/erp-types/new");

    const list = await screen.findByRole("list", { name: "What the assistant worked out" });
    const dupesItem = within(list).getByText("How we avoid sending an order twice").closest("li")!;

    await user.click(within(dupesItem).getByRole("button", { name: "See where this came from" }));

    expect(within(dupesItem).getByText(/From: Sales order API guide/)).toBeInTheDocument();
  });

  it("lets the approve action go through the shared approve/reject pattern (FE-09/BE-01)", async () => {
    mockGraphql({
      PendingApprovals: {
        pendingApprovals: [
          {
            approvalId: "apr_dyn",
            kind: "erp_type_draft",
            subjectId: "dynamics-365",
            status: "PENDING",
            requestedBy: "alice",
            requestedAt: "2026-01-01T00:00:00Z",
            decidedBy: null,
            decidedAt: null,
            note: null,
          },
        ],
      },
      ApproveRequest: { approveRequest: { approvalId: "apr_dyn", status: "APPROVED" } },
    });
    const user = userEvent.setup();
    renderApp("/setup/erp-types/new");

    await screen.findByText(/Waiting for approval — requested by alice/);
    await user.click(screen.getByRole("button", { name: "Approve" }));

    expect(await screen.findByRole("button", { name: "Approve" })).toBeInTheDocument();
  });

  it("has no one-off approve button standing in for the shared pattern", async () => {
    renderApp("/setup/erp-types/new");

    await screen.findByRole("heading", { level: 1, name: "Microsoft Dynamics 365" });
    expect(screen.queryByRole("button", { name: "Approve and use it" })).not.toBeInTheDocument();
  });
});
