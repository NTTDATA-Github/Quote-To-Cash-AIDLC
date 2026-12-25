import { afterEach, describe, expect, it, vi } from "vitest";
import { connectionsApi } from "./api";

/** Same shape as `OwnChanges.test.tsx`'s mock — keyed by GraphQL operation name. */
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

describe("the Connect wizard's draft persistence (BE-05)", () => {
  it("creates a draft through the real backend, not an in-memory fixture", async () => {
    mockGraphql({
      CreateConnectionDraft: {
        createConnectionDraft: {
          draftId: "draft_abc123",
          typeId: "odoo",
          reachedStep: 2,
          name: "",
          address: "",
          environment: null,
          signIn: { method: "password", loginUrl: "", appId: "", secretExpiresOn: null },
          secretInfo: null,
          subsidiaries: [],
          mapping: "standard",
        },
      },
    });
    const draft = await connectionsApi.createDraft({ typeId: "odoo" });
    expect(draft.id).toBe("draft_abc123");
    expect(draft.typeId).toBe("odoo");
    expect(draft.signIn.secret).toBeNull();
  });

  it("maps a tested sign-in's secret metadata back onto the draft", async () => {
    mockGraphql({
      SaveConnectionDraft: {
        saveConnectionDraft: {
          draftId: "draft_abc123",
          typeId: "odoo",
          reachedStep: 3,
          name: "Northstar",
          address: "https://odoo.example.com",
          environment: "production",
          signIn: { method: "password", loginUrl: "", appId: "integration", secretExpiresOn: null },
          secretInfo: { savedAt: "2026-12-24T00:00:00Z", savedBy: "a.rao", last4: "cr3t" },
          subsidiaries: [],
          mapping: "standard",
        },
      },
    });
    const draft = await connectionsApi.saveDraft({
      id: "draft_abc123",
      patch: { name: "Northstar", address: "https://odoo.example.com", environment: "production" },
      reachedStep: 2,
    });
    expect(draft.signIn.secret).toEqual({
      savedAt: "2026-12-24T00:00:00Z",
      savedBy: "a.rao",
      savedByYou: true,
      last4: "cr3t",
      expiresOn: null,
    });
  });
});

describe('the Connect wizard\'s "Go live" (BE-25)', () => {
  const instance = {
    erpInstanceId: "inst_f00dfeed0001",
    erpType: "ODOO",
    label: "Northstar",
    baseUrl: "https://odoo.example.com",
    credentials: { appId: "integration" },
    authType: "BASIC",
    status: "ACTIVE",
    environment: "production",
    since: "2026-12-24T00:00:00Z",
    timeoutSeconds: 30,
    health: "working",
    checks: [],
    secretInfo: { savedAt: "2026-12-24T00:00:00Z", savedBy: "a.rao", last4: "cr3t" },
    ownChanges: [],
    typeVersion: 1,
  };

  it("creates a real, persisted ErpInstance instead of pushing into a fixture array", async () => {
    mockGraphql({ CreateConnectionFromDraft: { createConnectionFromDraft: instance } });
    const detail = await connectionsApi.goLive("draft_abc123");
    expect(detail.id).toBe("inst_f00dfeed0001");
    expect(detail.typeId).toBe("odoo");
    expect(detail.typeShortName).toBe("Odoo");
    expect(detail.live).toBe(true);
    expect(detail.address).toBe("odoo.example.com");
  });

  it("reloading finds it again: `connection()` falls back to the real backend for an id that isn't a demo fixture", async () => {
    mockGraphql({ ConnectionInstances: { erpInstances: [instance] } });
    const reloaded = await connectionsApi.connection("inst_f00dfeed0001");
    expect(reloaded.id).toBe("inst_f00dfeed0001");
    expect(reloaded.name).toBe("Northstar");
  });
});
