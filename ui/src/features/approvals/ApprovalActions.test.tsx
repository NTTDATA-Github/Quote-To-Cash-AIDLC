import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, STORAGE_KEY, type BackOfficeRole } from "@/auth/AuthContext";
import { ApprovalActions } from "./ApprovalActions";

function fakeIdToken(roles: BackOfficeRole[], username: string): string {
  const claims = { tenant_id: "test-tenant", roles, email: "e", preferred_username: username };
  return `header.${btoa(JSON.stringify(claims))}.signature`;
}

function renderActions(roles: BackOfficeRole[], username: string, subjectId = "s1") {
  sessionStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      idToken: fakeIdToken(roles, username),
      accessToken: "x",
      refreshToken: "y",
      expiresAt: Date.now() + 3_600_000,
    }),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ApprovalActions kind="widget" subjectId={subjectId} />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

function mockGraphql(responses: Record<string, unknown>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((_url: string, init: RequestInit) => {
      const body = JSON.parse(init.body as string) as { query: string };
      const opName = /^\s*(?:mutation|query)\s+(\w+)/.exec(body.query)?.[1] ?? "";
      if (!(opName in responses)) throw new Error(`unmocked GraphQL operation: ${opName}`);
      const value = responses[opName];
      return { status: 200, json: () => Promise.resolve({ data: value }) } as Response;
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const PENDING_REQUEST = {
  approvalId: "apr_1",
  kind: "widget",
  subjectId: "s1",
  status: "PENDING",
  requestedBy: "alice",
  requestedAt: "2026-01-01T00:00:00Z",
  decidedBy: null,
  decidedAt: null,
  note: null,
};

describe("ApprovalActions (BE-01)", () => {
  it("shows nothing when there is no pending request for this subject", async () => {
    mockGraphql({ PendingApprovals: { pendingApprovals: [] } });
    const { container } = renderActions(["ADMIN"], "bob");
    await waitFor(() => {
      expect(container).toBeEmptyDOMElement();
    });
  });

  it("lets an admin who isn't the requester approve it", async () => {
    mockGraphql({
      PendingApprovals: { pendingApprovals: [PENDING_REQUEST] },
      ApproveRequest: { approveRequest: { approvalId: "apr_1", status: "APPROVED" } },
    });
    const user = userEvent.setup();
    renderActions(["ADMIN"], "bob");

    await screen.findByText(/Waiting for approval — requested by alice/);
    await user.click(screen.getByRole("button", { name: "Approve" }));

    expect(await screen.findByRole("button", { name: "Approve" })).toBeInTheDocument();
  });

  it("does not offer to decide a non-admin's own view, only explains why", async () => {
    mockGraphql({ PendingApprovals: { pendingApprovals: [PENDING_REQUEST] } });
    renderActions(["INTEGRATION"], "bob");

    await screen.findByText(/Waiting for approval — requested by alice/);
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText("Only an admin can approve or reject this.")).toBeInTheDocument();
  });

  it("blocks the requester from deciding their own request, even as an admin", async () => {
    mockGraphql({ PendingApprovals: { pendingApprovals: [PENDING_REQUEST] } });
    renderActions(["ADMIN"], "alice");

    await screen.findByText(/Waiting for approval — requested by alice/);
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(
      screen.getByText("You requested this — someone else must approve it."),
    ).toBeInTheDocument();
  });
});
