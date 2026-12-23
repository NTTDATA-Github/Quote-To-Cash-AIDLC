/*
 * Subsidiaries and the ERP connections they can use. Each method becomes one operator
 * GraphQL operation; until then `fixtureApi` serves fictional samples from memory.
 */
import { NotFoundError, RejectedError, respond } from "@/data/client";
import type { Id } from "@/data/types";
import { newId } from "@/lib/ids";
import {
  connectionFixtures,
  subsidiaryFixtures,
  type ConnectionRecord,
  type SubsidiaryRecord,
} from "./fixtures";
import type {
  AddSubsidiaryInput,
  ConnectionOption,
  ErpCompanyRef,
  RequestMoveInput,
  ResellerUse,
  SubsidiaryDetail,
  SubsidiaryProblem,
  SubsidiarySummary,
} from "./types";

export interface SubsidiariesApi {
  connections: () => Promise<ConnectionOption[]>;
  subsidiaries: () => Promise<SubsidiarySummary[]>;
  subsidiary: (id: Id) => Promise<SubsidiaryDetail>;
  /** Every reseller that buys from the subsidiary, most orders first. */
  subsidiaryResellers: (id: Id) => Promise<ResellerUse[]>;
  setSubsidiaryPaused: (input: { id: Id; paused: boolean }) => Promise<SubsidiaryDetail>;
  /** Asks to move the subsidiary to another connection. Nothing changes until it is approved. */
  requestMove: (input: RequestMoveInput) => Promise<SubsidiaryDetail>;
  /** Matches a product code to the ERP's code. Codes are shared by the connection's subsidiaries. */
  matchProduct: (input: {
    subsidiaryId: Id;
    productCode: string;
    erpCode: string;
  }) => Promise<SubsidiaryDetail>;
  addSubsidiary: (input: AddSubsidiaryInput) => Promise<SubsidiaryDetail>;
}

// ---------- Fixture implementation ----------

const store = {
  connections: structuredClone(connectionFixtures),
  subsidiaries: structuredClone(subsidiaryFixtures),
};

function connectionRecord(id: Id): ConnectionRecord {
  const found = store.connections.find((c) => c.id === id);
  if (!found) throw new NotFoundError("ERP connection");
  return found;
}

function subsidiaryRecord(id: Id): SubsidiaryRecord {
  const found = store.subsidiaries.find((s) => s.id === id);
  if (!found) throw new NotFoundError("Subsidiary");
  return found;
}

function onConnection(connectionId: Id): SubsidiaryRecord[] {
  return store.subsidiaries.filter((s) => s.connectionId === connectionId);
}

function toOption(c: ConnectionRecord): ConnectionOption {
  const users = onConnection(c.id);
  return {
    id: c.id,
    name: c.name,
    typeId: c.typeId,
    typeName: c.typeName,
    erpShortName: c.erpShortName,
    environment: c.environment,
    health: c.health,
    companyKind: c.companyKind,
    companyLabel: c.companyLabel,
    currency: c.currency,
    productOwner: c.productOwner,
    statusRulesVersion: c.statusRulesVersion,
    subsidiaryCount: users.length,
    companies: c.companies.map((co) => {
      const user = users.find((s) => s.company.kind === "list" && s.company.companyId === co.id);
      return { ...co, usedBy: user ? { id: user.id, name: user.name } : null };
    }),
  };
}

function problems(s: SubsidiaryRecord, c: ConnectionRecord): SubsidiaryProblem[] {
  const out: SubsidiaryProblem[] = [];
  if (s.heldOrders > 0) out.push({ kind: "held", count: s.heldOrders });
  if (c.health === "cant_sign_in" || c.health === "unreachable") out.push({ kind: "waiting" });
  return out;
}

function toSummary(s: SubsidiaryRecord): SubsidiarySummary {
  const c = connectionRecord(s.connectionId);
  return {
    id: s.id,
    name: s.name,
    connectionId: c.id,
    connectionName: c.name,
    company: s.company,
    status: s.status,
    problems: problems(s, c),
  };
}

/** Most orders first; among equals, the ones missing a customer ID first because their orders are held. */
function ranked(rows: ResellerUse[]): ResellerUse[] {
  return [...rows].sort(
    (a, b) =>
      b.orders30Days - a.orders30Days || Number(a.erpCustomerId !== null) - Number(b.erpCustomerId !== null),
  );
}

function companyOf(s: SubsidiaryRecord, c: ConnectionRecord) {
  const ref = s.company;
  return ref.kind === "list" ? c.companies.find((co) => co.id === ref.companyId) : undefined;
}

function toDetail(s: SubsidiaryRecord): SubsidiaryDetail {
  const c = connectionRecord(s.connectionId);
  const company = companyOf(s, c);
  return {
    ...toSummary(s),
    displayId: s.displayId,
    country: s.country,
    language: s.language,
    timeZone: s.timeZone,
    currency: company?.currency ?? c.currency,
    location: s.location,
    connection: toOption(c),
    sharedWith: onConnection(c.id)
      .filter((o) => o.id !== s.id)
      .map((o) => ({ id: o.id, name: o.name })),
    companyNameInErp: company?.name ?? null,
    pendingMove: s.pendingMove,
    resellers: { total: s.resellers.length, top: ranked(s.resellers).slice(0, 3) },
    products: c.products,
  };
}

function sameSalesArea(a: ErpCompanyRef, b: ErpCompanyRef): boolean {
  return (
    a.kind === "sap" &&
    b.kind === "sap" &&
    a.salesOrg === b.salesOrg &&
    a.channel === b.channel &&
    a.division === b.division
  );
}

/** A display ID like oc_f9d5c0211a49, as the server makes them. */
function displayId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(6));
  return `oc_${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

function todayIso(): string {
  const now = new Date();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${m}-${d}`;
}

export const fixtureApi: SubsidiariesApi = {
  connections: async () => respond(store.connections.map(toOption)),
  subsidiaries: async () => respond(store.subsidiaries.map(toSummary)),
  subsidiary: async (id) => respond(toDetail(subsidiaryRecord(id))),
  subsidiaryResellers: async (id) => respond(ranked(subsidiaryRecord(id).resellers)),

  setSubsidiaryPaused: async ({ id, paused }) => {
    const s = subsidiaryRecord(id);
    s.status = paused ? "paused" : "receiving";
    return respond(toDetail(s));
  },

  requestMove: async ({ subsidiaryId, toConnectionId, switchOverOn, note }) => {
    const s = subsidiaryRecord(subsidiaryId);
    const to = connectionRecord(toConnectionId);
    if (to.id === s.connectionId) throw new RejectedError(`${s.name} already uses ${to.name}.`);
    if (switchOverOn < todayIso()) throw new RejectedError("The switch-over date can't be in the past.");
    s.pendingMove = { toConnectionId: to.id, toConnectionName: to.name, switchOverOn, note };
    return respond(toDetail(s));
  },

  matchProduct: async ({ subsidiaryId, productCode, erpCode }) => {
    const s = subsidiaryRecord(subsidiaryId);
    const c = connectionRecord(s.connectionId);
    if (!c.products.unmatched.includes(productCode)) throw new NotFoundError(`Product ${productCode}`);
    if (!erpCode.trim()) throw new RejectedError("Enter the ERP's product code.");
    c.products = {
      matched: c.products.matched + 1,
      unmatched: c.products.unmatched.filter((p) => p !== productCode),
    };
    return respond(toDetail(s));
  },

  addSubsidiary: async (input) => {
    const c = connectionRecord(input.connectionId);
    const ref = input.company;
    if (c.companyKind !== ref.kind)
      throw new RejectedError(`${c.name} doesn't use that kind of ERP company.`);
    if (ref.kind === "list") {
      const co = toOption(c).companies.find((x) => x.id === ref.companyId);
      if (!co) throw new NotFoundError(`ERP company ${ref.companyId}`);
      if (co.usedBy) throw new RejectedError(`ERP company ${co.id} is already used by ${co.usedBy.name}.`);
    } else if (onConnection(c.id).some((s) => sameSalesArea(s.company, ref))) {
      throw new RejectedError("Another subsidiary already uses this sales area.");
    }
    const added: SubsidiaryRecord = {
      id: newId("sub"),
      name: input.name,
      displayId: displayId(),
      connectionId: c.id,
      company: ref,
      status: "receiving",
      country: input.country,
      language: input.language,
      timeZone: input.timeZone,
      location: null,
      heldOrders: 0,
      pendingMove: null,
      resellers: [],
    };
    store.subsidiaries.push(added);
    return respond(toDetail(added));
  },
};

export const subsidiariesApi: SubsidiariesApi = fixtureApi;
