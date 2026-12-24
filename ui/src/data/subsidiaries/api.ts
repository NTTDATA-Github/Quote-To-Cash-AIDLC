/*
 * Subsidiaries and the ERP connections they can use. `fixtureApi` serves fictional
 * samples from memory; `graphqlApi` (see bottom) calls the real operator API, selected
 * by `VITE_DATA_SOURCE` (see `../dataSource`) — same pattern as `data/orders/api.ts`.
 */
import {
  CREATE_SUBSIDIARY_MUTATION,
  ERP_INSTANCES_QUERY,
  type ErpInstance as AdminErpInstance,
  PAUSE_ERP_INSTANCE_MUTATION,
  REQUEST_SUBSIDIARY_MOVE_MUTATION,
  RESUME_ERP_INSTANCE_MUTATION,
  SET_ERP_ROUTE_MUTATION,
  SUBSIDIARIES_FULL_QUERY,
  SUBSIDIARY_QUERY,
  SUBSIDIARY_RESELLER_USAGE_QUERY,
  type SubsidiaryFull,
} from "@/api/queries/admin";
import { graphqlRequest } from "@/api/client";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError, respond } from "@/data/client";
import { usesGraphql } from "@/data/dataSource";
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
  CompanyKind,
  ConnectionOption,
  ErpCompanyRef,
  ErpTypeId,
  RequestMoveInput,
  ResellerUse,
  SetRouteInput,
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
  /** The subsidiary's first ERP route — immediate, no approval needed. */
  setRoute: (input: SetRouteInput) => Promise<SubsidiaryDetail>;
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

  setRoute: async ({ subsidiaryId, connectionId, company }) => {
    const s = subsidiaryRecord(subsidiaryId);
    connectionRecord(connectionId); // throws NotFoundError if it doesn't exist
    s.connectionId = connectionId;
    s.company = company;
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

// ---------- GraphQL implementation ----------

function request<TData>(query: string, variables: Record<string, unknown> = {}): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

interface ErpTypeMeta {
  typeId: ErpTypeId;
  typeName: string;
  erpShortName: string;
  companyKind: CompanyKind;
  companyLabel: string;
}

const ERP_TYPE_META: Record<string, ErpTypeMeta> = {
  ODOO: {
    typeId: "odoo",
    typeName: "Odoo",
    erpShortName: "Odoo",
    companyKind: "list",
    companyLabel: "Odoo company ID",
  },
  NETSUITE: {
    typeId: "netsuite",
    typeName: "NetSuite",
    erpShortName: "NetSuite",
    companyKind: "list",
    companyLabel: "NetSuite subsidiary ID",
  },
};

// No adapter in this codebase fetches a live company list for ANY ERP type (NetSuite,
// Odoo or SAP) — `erpType` is a free-form string (ADR-0021), so this is a cosmetic
// lookup only, not a capability the backend actually has. SAP is detected by name since
// it's the one type with a real adapter here (`sap_adapter.py`) but no catalog entry.
// ponytail: add real entries as ERP_CATALOG grows new types.
function erpTypeMeta(erpType: string): ErpTypeMeta {
  const upper = erpType.toUpperCase();
  if (upper.includes("SAP")) {
    return {
      typeId: "sap-s4",
      typeName: "SAP S/4HANA",
      erpShortName: "SAP",
      companyKind: "sap",
      companyLabel: "SAP sales area",
    };
  }
  return (
    ERP_TYPE_META[upper] ?? {
      typeId: "odoo",
      typeName: erpType,
      erpShortName: erpType,
      companyKind: "list",
      companyLabel: "ERP company ID",
    }
  );
}

function toCompanyRef(companyKind: CompanyKind, erpCompanyId: string): ErpCompanyRef {
  // The real SAP adapter only ever stores/matches the plain sales-org string (see
  // ErpCompanyType's docstring, schema.py) — channel/division are never persisted.
  return companyKind === "sap"
    ? { kind: "sap", salesOrg: erpCompanyId, channel: null, division: null }
    : { kind: "list", companyId: erpCompanyId };
}

function toProblem(p: { kind: string; count: number | null }): SubsidiaryProblem {
  return p.kind === "held" ? { kind: "held", count: p.count ?? 0 } : { kind: "waiting" };
}

/** There's no live company directory on the real backend (see `ErpCompanyType`'s
 * docstring) — a connection's `companies` list is always 0 or 1 item: whichever
 * subsidiary already routes there, derived from data already loaded here rather than a
 * separate `erpInstanceCompanies` call per connection (that query exists for direct
 * verification/other consumers — see BE-09's report). */
function toConnectionOption(c: AdminErpInstance, subsidiaries: SubsidiaryFull[]): ConnectionOption {
  const meta = erpTypeMeta(c.erpType);
  const owner = c.owningSubsidiaryId
    ? subsidiaries.find((s) => s.subsidiaryId === c.owningSubsidiaryId)
    : undefined;
  const companies =
    owner?.erpRoute != null
      ? [
          {
            id: owner.erpRoute.erpCompanyId,
            name: owner.name,
            currency: owner.currency,
            usedBy: { id: owner.subsidiaryId, name: owner.name },
          },
        ]
      : [];
  return {
    id: c.erpInstanceId,
    name: c.label,
    typeId: meta.typeId,
    typeName: meta.typeName,
    erpShortName: meta.erpShortName,
    environment: c.environment,
    health: c.health,
    companyKind: meta.companyKind,
    companyLabel: meta.companyLabel,
    companies,
    currency: owner?.currency ?? "",
    // No "product owner" concept exists on the real backend (a fixture-only cosmetic
    // string, e.g. "NetSuite account 1234567") — the connection's own label is the
    // closest honest stand-in. ponytail: revisit if this needs its own field.
    productOwner: c.label,
    statusRulesVersion: c.typeVersion,
    subsidiaryCount: owner ? 1 : 0,
  };
}

async function fetchResellerUsage(
  subsidiaryId: Id,
  top: number,
): Promise<{ total: number; top: ResellerUse[] }> {
  const { subsidiaryResellerUsage } = await request<{
    subsidiaryResellerUsage: {
      total: number;
      top: { resellerName: string; erpCustomerId: string | null; orders30Days: number }[];
    };
  }>(SUBSIDIARY_RESELLER_USAGE_QUERY, { subsidiaryId, top });
  return subsidiaryResellerUsage;
}

async function loadConnectionsAndSubsidiaries(): Promise<{
  connections: ConnectionOption[];
  subsidiaries: SubsidiaryFull[];
}> {
  const [{ erpInstances }, { subsidiaries }] = await Promise.all([
    request<{ erpInstances: AdminErpInstance[] }>(ERP_INSTANCES_QUERY),
    request<{ subsidiaries: SubsidiaryFull[] }>(SUBSIDIARIES_FULL_QUERY),
  ]);
  return { connections: erpInstances.map((c) => toConnectionOption(c, subsidiaries)), subsidiaries };
}

function toSummaryGql(s: SubsidiaryFull, connectionsById: Map<Id, ConnectionOption>): SubsidiarySummary {
  const conn = s.erpRoute ? (connectionsById.get(s.erpRoute.erpInstanceId) ?? null) : null;
  return {
    id: s.subsidiaryId,
    name: s.name,
    connectionId: conn?.id ?? null,
    connectionName: conn?.name ?? null,
    company:
      conn && s.erpRoute ? toCompanyRef(conn.companyKind, s.erpRoute.erpCompanyId) : null,
    status: s.status,
    problems: s.problems.map(toProblem),
  };
}

function asString(v: unknown): string {
  return typeof v === "string" ? v : "";
}

function toDetailGql(
  s: SubsidiaryFull,
  connections: ConnectionOption[],
  resellers: { total: number; top: ResellerUse[] },
): SubsidiaryDetail {
  const connectionsById = new Map(connections.map((c) => [c.id, c]));
  const summary = toSummaryGql(s, connectionsById);
  const pending = s.pendingRequest;
  const payload = pending?.payload ?? {};
  const toConnection = pending ? connectionsById.get(asString(payload.erp_instance_id)) : undefined;
  return {
    ...summary,
    displayId: s.subsidiaryId,
    country: s.country,
    language: s.language,
    timeZone: s.timeZone,
    currency: s.currency,
    location: s.location,
    connection: summary.connectionId ? (connectionsById.get(summary.connectionId) ?? null) : null,
    // The real backend has no "subsidiaries sharing a connection" concept — a connection
    // belongs to at most one (`subsidiary_routes_connection_uq`), unlike the fixtures'
    // many-per-connection model. See BE-09's report.
    sharedWith: [],
    companyNameInErp: null,
    pendingMove:
      pending && toConnection
        ? {
            toConnectionId: toConnection.id,
            toConnectionName: toConnection.name,
            switchOverOn: asString(payload.switch_over_on),
            note: asString(payload.note),
          }
        : null,
    resellers,
    // No backend concept of per-connection product-code matching exists yet (BE-09's
    // report) — shown as unavailable rather than a misleading "0 matched".
    products: { matched: 0, unmatched: [] },
  };
}

export const graphqlApi: SubsidiariesApi = {
  connections: async () => (await loadConnectionsAndSubsidiaries()).connections,

  subsidiaries: async () => {
    const { connections, subsidiaries } = await loadConnectionsAndSubsidiaries();
    const connectionsById = new Map(connections.map((c) => [c.id, c]));
    return subsidiaries.map((s) => toSummaryGql(s, connectionsById));
  },

  subsidiary: async (id) => {
    const [{ subsidiary }, { connections }, resellerUsage] = await Promise.all([
      request<{ subsidiary: SubsidiaryFull | null }>(SUBSIDIARY_QUERY, { subsidiaryId: id }),
      loadConnectionsAndSubsidiaries(),
      fetchResellerUsage(id, 3),
    ]);
    if (!subsidiary) throw new NotFoundError("Subsidiary");
    return toDetailGql(subsidiary, connections, resellerUsage);
  },

  subsidiaryResellers: async (id) => (await fetchResellerUsage(id, 1000)).top,

  // Nothing pauses a subsidiary directly on the real backend — only `pauseErpInstance`
  // pauses the connection it routes through (BE-09 ticket text). Equivalent while
  // connections are 1:1 with subsidiaries, but it pauses the whole connection, which
  // would affect any other subsidiary sharing it if that constraint is ever relaxed.
  setSubsidiaryPaused: async ({ id, paused }) => {
    const current = await graphqlApi.subsidiary(id);
    if (!current.connection) {
      throw new RejectedError(`${current.name} has no ERP connection yet.`);
    }
    await request(paused ? PAUSE_ERP_INSTANCE_MUTATION : RESUME_ERP_INSTANCE_MUTATION, {
      erpInstanceId: current.connection.id,
    });
    return graphqlApi.subsidiary(id);
  },

  setRoute: async ({ subsidiaryId, connectionId, company }) => {
    const erpCompanyId = company.kind === "list" ? company.companyId : company.salesOrg;
    await request(SET_ERP_ROUTE_MUTATION, {
      subsidiaryId,
      erpInstanceId: connectionId,
      erpCompanyId,
    });
    return graphqlApi.subsidiary(subsidiaryId);
  },

  requestMove: async ({ subsidiaryId, toConnectionId, company, switchOverOn, note }) => {
    const erpCompanyId = company.kind === "list" ? company.companyId : company.salesOrg;
    await request(REQUEST_SUBSIDIARY_MOVE_MUTATION, {
      subsidiaryId,
      erpInstanceId: toConnectionId,
      erpCompanyId,
      switchOverOn,
      note,
    });
    return graphqlApi.subsidiary(subsidiaryId);
  },

  // No backend mutation matches a product code to an ERP code yet (BE-09's report) —
  // refused clearly rather than silently doing nothing.
  matchProduct: () => {
    throw new RejectedError("Matching product codes isn't wired to the real backend yet.");
  },

  addSubsidiary: async (input) => {
    const { createSubsidiary } = await request<{ createSubsidiary: { subsidiaryId: string } }>(
      CREATE_SUBSIDIARY_MUTATION,
      { name: input.name, country: input.country, language: input.language, timeZone: input.timeZone },
    );
    const erpCompanyId = input.company.kind === "list" ? input.company.companyId : input.company.salesOrg;
    await request(SET_ERP_ROUTE_MUTATION, {
      subsidiaryId: createSubsidiary.subsidiaryId,
      erpInstanceId: input.connectionId,
      erpCompanyId,
    });
    return graphqlApi.subsidiary(createSubsidiary.subsidiaryId);
  },
};

export const subsidiariesApi: SubsidiariesApi = usesGraphql ? graphqlApi : fixtureApi;
