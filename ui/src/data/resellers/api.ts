/*
 * Resellers: which subsidiaries they buy from, their quotes and where we send updates.
 * Each method becomes one operator GraphQL operation; until then `fixtureApi` serves
 * fictional samples from memory.
 */
import { NotFoundError, RejectedError, respond } from "@/data/client";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import type { Id } from "@/data/types";
import { newId } from "@/lib/ids";
import { resellerFixtures, type ResellerRecord } from "./fixtures";
import {
  MAX_ENDPOINTS,
  type BuysFrom,
  type Endpoint,
  type EndpointState,
  type QuoteInput,
  type RegisteredReseller,
  type RegisterResellerInput,
  type ResellerDetail,
  type ResellerProblem,
  type ResellerSummary,
  type TestResult,
  type UpdateType,
} from "./types";

interface EndpointRef {
  resellerId: Id;
  endpointId: Id;
}

export interface ResellersApi {
  resellers: () => Promise<ResellerSummary[]>;
  reseller: (id: Id) => Promise<ResellerDetail>;
  setResellerPaused: (input: { id: Id; paused: boolean }) => Promise<ResellerDetail>;
  setCustomerId: (input: {
    resellerId: Id;
    subsidiaryId: Id;
    erpCustomerId: string | null;
  }) => Promise<ResellerDetail>;
  addBuysFrom: (input: {
    resellerId: Id;
    subsidiaryId: Id;
    erpCustomerId: string | null;
  }) => Promise<ResellerDetail>;
  /** Sends a signed test update to a saved endpoint. */
  testEndpoint: (ref: EndpointRef) => Promise<TestResult>;
  /** Sends a test update to a URL that isn't saved yet, while registering. */
  testUrl: (url: string) => Promise<TestResult>;
  updateEndpoint: (input: EndpointRef & { url: string }) => Promise<ResellerDetail>;
  setEndpointPaused: (input: EndpointRef & { paused: boolean }) => Promise<ResellerDetail>;
  addEndpoint: (input: { resellerId: Id; url: string }) => Promise<ResellerDetail>;
  issueQuote: (input: QuoteInput) => Promise<ResellerDetail>;
  setUpdateTypes: (input: { resellerId: Id; updateTypes: UpdateType[] }) => Promise<ResellerDetail>;
  register: (input: RegisterResellerInput) => Promise<RegisteredReseller>;
}

// ---------- Fixture implementation ----------

const store = {
  resellers: structuredClone(resellerFixtures),
  /** What a paused endpoint goes back to when resumed. */
  beforePause: new Map<Id, EndpointState>(),
};

const RESELLER_ID = /^tnt_[a-z0-9_]+$/;

function record(id: Id): ResellerRecord {
  const found = store.resellers.find((r) => r.id === id);
  if (!found) throw new NotFoundError("Reseller");
  return found;
}

function endpointOf(r: ResellerRecord, id: Id): Endpoint {
  const found = r.endpoints.find((e) => e.id === id);
  if (!found) throw new NotFoundError("Endpoint");
  return found;
}

function buysFromOf(r: ResellerRecord, subsidiaryId: Id): BuysFrom {
  const found = r.buysFrom.find((b) => b.subsidiaryId === subsidiaryId);
  if (!found) throw new NotFoundError("Subsidiary");
  return found;
}

function assertHttps(url: string) {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new RejectedError("Use a full https:// address.");
  }
  if (parsed.protocol !== "https:") throw new RejectedError("Use a full https:// address.");
}

function problems(r: ResellerRecord): ResellerProblem[] {
  const out: ResellerProblem[] = [];
  const failing = r.endpoints.filter((e) => e.state.kind === "failing").length;
  if (failing > 0) out.push({ kind: "endpoint_failing", count: failing });
  if (r.buysFrom.length === 0 || r.buysFrom.some((b) => b.erpCustomerId === null)) {
    out.push({ kind: "setup_missing" });
  }
  return out;
}

function toSummary(r: ResellerRecord): ResellerSummary {
  return {
    id: r.id,
    name: r.name,
    status: r.status,
    subsidiaryCount: r.buysFrom.length,
    problems: problems(r),
  };
}

function toDetail(r: ResellerRecord): ResellerDetail {
  return {
    ...toSummary(r),
    contactEmail: r.contactEmail,
    buysFrom: r.buysFrom,
    endpoints: r.endpoints,
    signingSecretEnding: r.signingSecretEnding,
    quotes: r.quotes,
    updateTypes: r.updateTypes,
    channels: r.channels,
  };
}

async function subsidiaryRef(subsidiaryId: Id): Promise<Omit<BuysFrom, "erpCustomerId">> {
  const all = await subsidiariesApi.subsidiaries();
  const s = all.find((x) => x.id === subsidiaryId);
  if (!s) throw new NotFoundError("Subsidiary");
  if (s.connectionId === null || s.connectionName === null) {
    throw new RejectedError(`${s.name} has no ERP connection yet — set one up before adding resellers.`);
  }
  return {
    subsidiaryId: s.id,
    subsidiaryName: s.name,
    connectionId: s.connectionId,
    connectionName: s.connectionName,
  };
}

function randomHex(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}

function newEndpoint(url: string): Endpoint {
  return {
    id: newId("ep"),
    url,
    state: { kind: "delivering", deliveredPercent7Days: 100, lastUpdateAt: null },
  };
}

function testAnswer(state: EndpointState | null, url: string): TestResult {
  if (new URL(url).hostname.endsWith(".invalid")) return { ok: false, answer: null, millis: 0 };
  if (state?.kind === "failing") return { ok: false, answer: state.answer, millis: 412 };
  return { ok: true, answer: 200, millis: 142 };
}

export const fixtureApi: ResellersApi = {
  resellers: async () => respond(store.resellers.map(toSummary)),
  reseller: async (id) => respond(toDetail(record(id))),

  setResellerPaused: async ({ id, paused }) => {
    const r = record(id);
    r.status = paused ? "paused" : "active";
    return respond(toDetail(r));
  },

  setCustomerId: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const r = record(resellerId);
    buysFromOf(r, subsidiaryId).erpCustomerId = erpCustomerId?.trim() || null;
    return respond(toDetail(r));
  },

  addBuysFrom: async ({ resellerId, subsidiaryId, erpCustomerId }) => {
    const r = record(resellerId);
    if (r.buysFrom.some((b) => b.subsidiaryId === subsidiaryId)) {
      throw new RejectedError("They already buy from this subsidiary.");
    }
    const ref = await subsidiaryRef(subsidiaryId);
    r.buysFrom.push({ ...ref, erpCustomerId: erpCustomerId?.trim() || null });
    return respond(toDetail(r));
  },

  testEndpoint: async ({ resellerId, endpointId }) => {
    const e = endpointOf(record(resellerId), endpointId);
    const state = e.state.kind === "paused" ? (store.beforePause.get(e.id) ?? null) : e.state;
    return respond(testAnswer(state, e.url));
  },

  testUrl: async (url) => {
    assertHttps(url);
    return respond(testAnswer(null, url));
  },

  updateEndpoint: async ({ resellerId, endpointId, url }) => {
    assertHttps(url);
    const r = record(resellerId);
    endpointOf(r, endpointId).url = url;
    return respond(toDetail(r));
  },

  setEndpointPaused: async ({ resellerId, endpointId, paused }) => {
    const r = record(resellerId);
    const e = endpointOf(r, endpointId);
    if (paused && e.state.kind !== "paused") {
      store.beforePause.set(e.id, e.state);
      e.state = { kind: "paused", queued: e.state.kind === "failing" ? e.state.queued : 0 };
    } else if (!paused && e.state.kind === "paused") {
      e.state = store.beforePause.get(e.id) ?? {
        kind: "delivering",
        deliveredPercent7Days: 100,
        lastUpdateAt: null,
      };
      store.beforePause.delete(e.id);
    }
    return respond(toDetail(r));
  },

  addEndpoint: async ({ resellerId, url }) => {
    assertHttps(url);
    const r = record(resellerId);
    if (r.endpoints.length >= MAX_ENDPOINTS) throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    r.endpoints.push(newEndpoint(url));
    return respond(toDetail(r));
  },

  issueQuote: async ({ resellerId, subsidiaryId, product, unitPrice, currency, validUntil }) => {
    const r = record(resellerId);
    const from = buysFromOf(r, subsidiaryId);
    if (!(unitPrice > 0)) throw new RejectedError("The unit price must be more than 0.");
    r.quotes.unshift({
      id: `qot_${randomHex(6)}`,
      subsidiaryId,
      subsidiaryName: from.subsidiaryName,
      product,
      unitPrice,
      currency,
      validUntil,
      status: "issued",
    });
    return respond(toDetail(r));
  },

  setUpdateTypes: async ({ resellerId, updateTypes }) => {
    const r = record(resellerId);
    r.updateTypes = updateTypes;
    return respond(toDetail(r));
  },

  register: async (input) => {
    if (!RESELLER_ID.test(input.id)) {
      throw new RejectedError("Reseller IDs use lowercase letters, digits and _, and start with tnt_.");
    }
    if (store.resellers.some((r) => r.id === input.id)) {
      throw new RejectedError(`The reseller ID ${input.id} is already taken.`);
    }
    if (input.endpoints.length > MAX_ENDPOINTS) throw new RejectedError(`Up to ${MAX_ENDPOINTS} endpoints.`);
    input.endpoints.forEach(assertHttps);
    const buysFrom = await Promise.all(
      input.buysFrom.map(async (b) => ({
        ...(await subsidiaryRef(b.subsidiaryId)),
        erpCustomerId: b.erpCustomerId?.trim() || null,
      })),
    );
    const apiKey = input.orderApi ? `o2c_key_${randomHex(20)}` : null;
    const signingSecret = `whsec_${randomHex(24)}`;
    const added: ResellerRecord = {
      id: input.id,
      name: input.name,
      contactEmail: input.contactEmail,
      status: "active",
      buysFrom,
      endpoints: input.endpoints.map(newEndpoint),
      signingSecretEnding: signingSecret.slice(-4),
      quotes: [],
      updateTypes: input.updateTypes,
      channels: {
        api: apiKey ? { clientId: input.id, keyEnding: apiKey.slice(-4) } : null,
        files: input.orderFiles ? "Not set up yet" : null,
        autoCreate: { on: false, afterCleanOrders: 10 },
      },
    };
    store.resellers.push(added);
    return respond({ reseller: toDetail(added), apiKey, signingSecret });
  },
};

export const resellersApi: ResellersApi = fixtureApi;
