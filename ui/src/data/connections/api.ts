/*
 * ERP connections and the Connect wizard. Each method becomes one operator GraphQL
 * operation when its backend lands; until then `fixtureConnectionsApi` serves fictional
 * samples from an in-memory store, so changes survive until the page is reloaded.
 * Secrets go in and never come out: the store keeps only their last 4 characters.
 *
 * `proposeConnectionChange`/`addProposedChange` are the one exception (BE-02), same
 * reasoning as `data/mapping/api.ts`'s `chat`/`applyChatChange` (BE-13): they always call
 * the real operator GraphQL API's connection-override chat extraction, against this
 * connection's real, currently-effective field overrides — not gated by `usesGraphql`
 * like the rest of this file, and not reading or writing the fixture store above.
 */
import { graphqlRequest } from "@/api/client";
import {
  APPLY_CONNECTION_FIELD_OVERRIDE_MUTATION,
  type ConnectionOverrideReply,
  PROPOSE_CONNECTION_FIELD_OVERRIDE_MUTATION,
} from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError, respond } from "@/data/client";
import type { Id } from "@/data/types";
import { newId } from "@/lib/ids";
import {
  connectionFixtures,
  currentOperatorName,
  dryRunOrderFixture,
  knownSalesOrgFixtures,
  portalProductFixtures,
  productMatchFixtures,
  rejectedSecretFixtures,
  wizardErpTypeFixtures,
} from "./fixtures";
import { deriveHealth, runChecks, toSummary } from "./rules";
import type {
  ChatTurn,
  ConnectionChangeProposal,
  ConnectionChatReply,
  ConnectionDetail,
  ConnectionDraft,
  ConnectionSummary,
  DraftPatch,
  DraftSignIn,
  DryRunCheck,
  DryRunResult,
  ProductMatchResult,
  SecretInfo,
  SignInInvite,
  WizardErpType,
} from "./types";

function gqlRequest<TData>(query: string, variables: Record<string, unknown>): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

export interface ConnectionsApi {
  connections: () => Promise<ConnectionSummary[]>;
  connection: (id: Id) => Promise<ConnectionDetail>;
  /** Runs every check now. */
  testConnection: (id: Id) => Promise<ConnectionDetail>;
  setPaused: (input: { connectionId: Id; paused: boolean }) => Promise<ConnectionDetail>;
  /** Replaces the secret. The answer carries only its last 4 characters. */
  updateSignIn: (input: { connectionId: Id; secret: string }) => Promise<ConnectionDetail>;
  updateOwnChange: (input: { connectionId: Id; changeId: Id; description: string }) => Promise<ConnectionDetail>;
  removeOwnChange: (input: { connectionId: Id; changeId: Id }) => Promise<ConnectionDetail>;
  /** Sends the conversation so far plus a new message to the real connection-override chat
   * extraction (BE-02); returns a proposed override to review, or (when it couldn't
   * confidently produce one) a clarifying question — never both, never a free-text echo. */
  proposeConnectionChange: (
    input: { connectionId: Id; request: string; history: ChatTurn[] },
  ) => Promise<ConnectionChatReply>;
  /** Accepts a chat-proposed override: merges it into this connection's own draft, keeping
   * every other override as it was. Still waits for approval before orders use it. */
  addProposedChange: (input: { connectionId: Id; change: ConnectionChangeProposal }) => Promise<void>;
  setRequestLimit: (input: { connectionId: Id; maxConcurrent: number }) => Promise<ConnectionDetail>;

  wizardErpTypes: () => Promise<WizardErpType[]>;
  connectionDraft: (id: Id) => Promise<ConnectionDraft>;
  createDraft: (input: { typeId: Id }) => Promise<ConnectionDraft>;
  saveDraft: (input: { id: Id; patch: DraftPatch; reachedStep: number }) => Promise<ConnectionDraft>;
  deleteDraft: (id: Id) => Promise<null>;
  testDraftSignIn: (
    input: { draftId: Id; secret: string } & Pick<DraftSignIn, "method" | "loginUrl" | "appId" | "secretExpiresOn">,
  ) => Promise<ConnectionDraft>;
  sendSignInInvite: (input: { draftId: Id; email: string }) => Promise<SignInInvite>;
  uploadProductMatches: (input: { draftId: Id; file: File }) => Promise<ProductMatchResult>;
  copyProductMatches: (input: { draftId: Id }) => Promise<ProductMatchResult>;
  dryRun: (draftId: Id) => Promise<DryRunResult>;
  /** Creates the connection from the draft and starts sending real orders. */
  goLive: (draftId: Id) => Promise<ConnectionDetail>;
}

// ---------- Fixture implementation ----------

const store = {
  connections: structuredClone(connectionFixtures),
  rejectedSecrets: new Set(rejectedSecretFixtures),
  drafts: new Map<Id, ConnectionDraft>(),
};

const nowIso = () => new Date().toISOString();
const CODE = /^[A-Za-z0-9._-]{1,40}$/;

function findConnection(id: Id): ConnectionDetail {
  const found = store.connections.find((c) => c.id === id);
  if (!found) throw new NotFoundError("Connection");
  return found;
}

function findDraft(id: Id): ConnectionDraft {
  const found = store.drafts.get(id);
  if (!found) throw new NotFoundError("This setup");
  return found;
}

function findType(id: Id): WizardErpType {
  const found = wizardErpTypeFixtures.find((t) => t.id === id);
  if (!found) throw new NotFoundError("ERP type");
  return found;
}

function savedSecret(secret: string, expiresOn: string | null): SecretInfo {
  if (secret.trim().length < 8) throw new RejectedError("The secret is too short.");
  return {
    savedAt: nowIso(),
    savedBy: currentOperatorName,
    savedByYou: true,
    last4: secret.slice(-4),
    expiresOn,
  };
}

/** Applies a change to a connection and recomputes its health. */
function changeConnection(id: Id, change: (c: ConnectionDetail) => void): ConnectionDetail {
  const c = findConnection(id);
  change(c);
  c.health = deriveHealth(c);
  return c;
}

// Real extraction (BE-02) — see this file's header comment for why these two aren't a
// fixture, unlike everything else here.
async function proposeFieldOverride(
  connection: ConnectionDetail,
  message: string,
  history: ChatTurn[],
): Promise<ConnectionChatReply> {
  const data = await gqlRequest<{ proposeConnectionFieldOverride: ConnectionOverrideReply }>(
    PROPOSE_CONNECTION_FIELD_OVERRIDE_MUTATION,
    {
      erpType: connection.typeId,
      erpInstanceId: connection.id,
      connectionName: connection.name,
      message,
      history,
    },
  );
  const reply = data.proposeConnectionFieldOverride;
  if (!reply.change) {
    return {
      proposal: null,
      clarification: reply.clarification ?? "I couldn't make sense of that — could you rephrase it?",
    };
  }
  const c = reply.change;
  return {
    proposal: {
      connectionId: connection.id,
      connectionName: connection.name,
      typeShortName: connection.typeShortName,
      fieldKey: c.fieldKey,
      target: c.target,
      oldTransform: c.oldTransform,
      oldRule: c.oldRule,
      newTransform: c.newTransform,
      newRule: c.newRule,
      why: c.why,
      confidence: c.confidence,
      baseToken: reply.baseToken,
      overridesLiveChange: reply.overridesLiveChange,
      checks: reply.exampleChecks,
    },
    clarification: null,
  };
}

async function applyFieldOverride(
  connection: ConnectionDetail,
  change: ConnectionChangeProposal,
): Promise<void> {
  const result = await gqlRequest<{ applyConnectionFieldOverride: boolean }>(
    APPLY_CONNECTION_FIELD_OVERRIDE_MUTATION,
    {
      erpType: connection.typeId,
      erpInstanceId: connection.id,
      fieldKey: change.fieldKey,
      newTransform: change.newTransform,
      newRule: change.newRule,
      baseToken: change.baseToken,
    },
  );
  if (!result.applyConnectionFieldOverride) {
    throw new RejectedError("Couldn't save that change for this connection — it may need another look.");
  }
}

function newDraft(typeId: Id): ConnectionDraft {
  findType(typeId);
  return {
    id: newId("draft"),
    typeId,
    reachedStep: 2,
    name: "",
    address: "",
    environment: null,
    signIn: { method: "oauth_client_credentials", loginUrl: "", appId: "", secret: null, secretExpiresOn: null },
    subsidiaries: [],
    mapping: "standard",
    products: structuredClone(portalProductFixtures),
  };
}

function applyPatch(draft: ConnectionDraft, patch: DraftPatch) {
  if (patch.typeId !== undefined && patch.typeId !== draft.typeId) {
    findType(patch.typeId);
    draft.typeId = patch.typeId;
    // Sales areas and product codes belong to one kind of ERP.
    draft.subsidiaries = [];
    draft.products = structuredClone(portalProductFixtures);
  }
  if (patch.name !== undefined) draft.name = patch.name;
  if (patch.address !== undefined) draft.address = patch.address;
  if (patch.environment !== undefined) draft.environment = patch.environment;
  if (patch.signIn) draft.signIn = { ...draft.signIn, ...patch.signIn };
  if (patch.subsidiaries) {
    if (draft.typeId === "sap-s4") {
      for (const s of patch.subsidiaries) {
        if (s.erpCompany.kind === "sap_sales_area" && !knownSalesOrgFixtures.includes(s.erpCompany.salesOrg)) {
          throw new RejectedError(`Sales organization ${s.erpCompany.salesOrg} doesn't exist in SAP.`);
        }
      }
    }
    draft.subsidiaries = patch.subsidiaries;
  }
  if (patch.mapping) draft.mapping = patch.mapping;
  if (patch.products) {
    for (const p of patch.products) {
      const product = draft.products.find((x) => x.productId === p.productId);
      if (!product) throw new NotFoundError("Product");
      if (p.erpCode !== null && !CODE.test(p.erpCode)) {
        throw new RejectedError(`"${p.erpCode}" is not a valid product code.`);
      }
      product.erpCode = p.erpCode;
    }
  }
}

function readText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      resolve(typeof reader.result === "string" ? reader.result : "");
    };
    reader.onerror = () => {
      reject(new RejectedError("The file couldn't be read."));
    };
    reader.readAsText(file);
  });
}

/** Rows of "portal product code, ERP code". A header row is skipped. */
function matchRows(draft: ConnectionDraft, text: string): Omit<ProductMatchResult, "draft"> {
  const matched: ProductMatchResult["matched"] = [];
  let skippedRows = 0;
  const rows = text
    .split(/\r?\n/)
    .map((line) => line.split(/[,;\t]/).map((cell) => cell.trim().replace(/^"|"$/g, "")))
    .filter((cells) => cells.some(Boolean));
  rows.forEach(([portal = "", erpCode = ""], i) => {
    const product = draft.products.find(
      (p) => p.code.toLowerCase() === portal.toLowerCase() || p.name.toLowerCase() === portal.toLowerCase(),
    );
    if (product && CODE.test(erpCode)) {
      product.erpCode = erpCode;
      matched.push({ productId: product.productId, erpCode });
    } else if (!(i === 0 && /product|code/i.test(portal))) {
      skippedRows += 1;
    }
  });
  return { matched, skippedRows };
}

function dryRunOf(draft: ConnectionDraft): DryRunResult {
  const type = findType(draft.typeId);
  const codeOf = (code: string) => draft.products.find((p) => p.code === code)?.erpCode ?? null;
  const lines = dryRunOrderFixture.lines;
  const linesReady = lines.every((l) => codeOf(l.code) !== null);
  const pieces = lines.reduce((sum, l) => sum + l.quantity, 0);
  const unmatched = draft.products.filter((p) => p.erpCode === null).length;
  const first = draft.subsidiaries[0];

  const checks: DryRunCheck[] = [
    draft.signIn.secret
      ? { label: "We can sign in", outcome: "passed" }
      : { label: "We can't sign in yet. Save and test sign-in first.", outcome: "failed", fixStep: 3 },
    { label: "We check the order isn't already in their system", outcome: "passed" },
  ];
  if (!first) {
    checks.push({ label: "No subsidiary uses this connection yet.", outcome: "failed", fixStep: 4 });
  }
  checks.push(
    linesReady
      ? {
          label: `The order is ready to send: ${lines.length} products, ${pieces} pieces`,
          outcome: "passed",
        }
      : {
          label: "The test order has products without a code, so it would be held.",
          outcome: "failed",
          fixStep: 6,
        },
  );
  if (unmatched > 0) {
    checks.push({
      label:
        unmatched === 1
          ? "1 product isn't matched yet. Orders with it would be held."
          : `${unmatched} products aren't matched yet. Orders with them would be held.`,
      outcome: "warning",
      fixStep: 6,
    });
  }

  const lineText = lines
    .map((l) => {
      const code = codeOf(l.code);
      return code ? `${code} × ${l.quantity}` : `${l.code} × ${l.quantity} (not matched)`;
    })
    .join(", ");
  const company = first?.erpCompany;
  const receives: DryRunResult["receives"] = [
    { label: "Reseller's customer number", value: dryRunOrderFixture.customerNumber },
    { label: "Reseller's PO number", value: dryRunOrderFixture.poNumber },
  ];
  if (company?.kind === "sap_sales_area") {
    receives.push({ label: "Sales organization", value: company.salesOrg, fromStep: 4 });
  } else if (company?.kind === "netsuite_subsidiary") {
    receives.push({ label: "Subsidiary ID", value: company.subsidiaryId, fromStep: 4 });
  }
  receives.push({ label: "Lines", value: lineText });

  const items = lines.map((l) => ({ code: codeOf(l.code) ?? l.code, quantity: l.quantity }));
  const body =
    type.id === "sap-s4"
      ? {
          SalesOrderType: "OR",
          SalesOrganization: company?.kind === "sap_sales_area" ? company.salesOrg : null,
          DistributionChannel: company?.kind === "sap_sales_area" ? company.channel : null,
          OrganizationDivision: company?.kind === "sap_sales_area" ? company.division : null,
          SoldToParty: dryRunOrderFixture.customerNumber,
          PurchaseOrderByCustomer: dryRunOrderFixture.poNumber,
          to_Item: items.map((i) => ({ Material: i.code, RequestedQuantity: String(i.quantity) })),
        }
      : {
          subsidiary: { id: company?.kind === "netsuite_subsidiary" ? company.subsidiaryId : null },
          entity: { id: dryRunOrderFixture.customerNumber },
          otherRefNum: dryRunOrderFixture.poNumber,
          item: { items: items.map((i) => ({ item: { externalId: i.code }, quantity: i.quantity })) },
        };
  const path =
    type.id === "sap-s4" ? "/sap/opu/odata/sap/API_SALES_ORDER_SRV/A_SalesOrder" : "/services/rest/record/v1/salesOrder";
  const host = draft.address.replace(/^https:\/\//, "").replace(/\/$/, "");
  return {
    checks,
    receives,
    request: `POST https://${host}${path}\nContent-Type: application/json\n\n${JSON.stringify(body, null, 2)}`,
  };
}

function connectionFromDraft(draft: ConnectionDraft): ConnectionDetail {
  const type = findType(draft.typeId);
  const now = nowIso();
  const detail: ConnectionDetail = {
    id: newId("connection"),
    name: draft.name,
    typeId: type.id,
    typeName: type.name,
    typeShortName: type.shortName,
    typeVersion: type.id === "sap-s4" ? 1 : 3,
    environment: draft.environment ?? "production",
    live: true,
    paused: false,
    health: "working",
    since: now,
    address: draft.address.replace(/^https:\/\//, "").replace(/\/$/, ""),
    sapClient: null,
    timeoutSeconds: 45,
    signIn: {
      method: draft.signIn.method,
      loginUrl: draft.signIn.loginUrl || null,
      appId: draft.signIn.appId,
      secret: draft.signIn.secret,
    },
    checks: [],
    checksRunAt: now,
    ownChanges: [],
    subsidiaries: draft.subsidiaries,
    requestLimit: { maxConcurrent: 4, inUse: 0 },
    polling: { openOrders: 0, batchSize: 50, everyMinutes: 15, olderThanDays: 14, olderEveryHours: 2 },
  };
  detail.checks = runChecks({ connection: detail, secretRejected: false, now });
  detail.health = deriveHealth(detail);
  return detail;
}

export const fixtureConnectionsApi: ConnectionsApi = {
  connections: async () => respond(store.connections.map(toSummary)),
  connection: async (id) => respond(findConnection(id)),
  testConnection: async (id) =>
    respond(
      changeConnection(id, (c) => {
        const now = nowIso();
        c.checks = runChecks({ connection: c, secretRejected: store.rejectedSecrets.has(c.id), now });
        c.checksRunAt = now;
      }),
    ),
  setPaused: async ({ connectionId, paused }) =>
    respond(
      changeConnection(connectionId, (c) => {
        if (!c.live) throw new RejectedError(`${c.name} is not live, so it can't be paused.`);
        c.paused = paused;
      }),
    ),
  updateSignIn: async ({ connectionId, secret }) =>
    respond(
      changeConnection(connectionId, (c) => {
        c.signIn.secret = savedSecret(secret, c.signIn.secret?.expiresOn ?? null);
        store.rejectedSecrets.delete(c.id);
      }),
    ),
  updateOwnChange: async ({ connectionId, changeId, description }) =>
    respond(
      changeConnection(connectionId, (c) => {
        const change = c.ownChanges.find((x) => x.id === changeId);
        if (!change) throw new NotFoundError("Change");
        change.description = description;
        // A changed change waits for approval again.
        change.state = "waiting_for_approval";
      }),
    ),
  removeOwnChange: async ({ connectionId, changeId }) =>
    respond(
      changeConnection(connectionId, (c) => {
        if (!c.ownChanges.some((x) => x.id === changeId)) throw new NotFoundError("Change");
        c.ownChanges = c.ownChanges.filter((x) => x.id !== changeId);
      }),
    ),
  proposeConnectionChange: ({ connectionId, request, history }) =>
    proposeFieldOverride(findConnection(connectionId), request, history),
  addProposedChange: ({ connectionId, change }) => applyFieldOverride(findConnection(connectionId), change),
  setRequestLimit: async ({ connectionId, maxConcurrent }) =>
    respond(
      changeConnection(connectionId, (c) => {
        if (!Number.isInteger(maxConcurrent) || maxConcurrent < 1 || maxConcurrent > 20) {
          throw new RejectedError("Allow between 1 and 20 requests at once.");
        }
        c.requestLimit.maxConcurrent = maxConcurrent;
      }),
    ),

  wizardErpTypes: () => respond(wizardErpTypeFixtures),
  connectionDraft: async (id) => respond(findDraft(id)),
  createDraft: async ({ typeId }) => {
    const draft = newDraft(typeId);
    store.drafts.set(draft.id, draft);
    return respond(draft);
  },
  saveDraft: async ({ id, patch, reachedStep }) => {
    const draft = findDraft(id);
    const next = structuredClone(draft);
    applyPatch(next, patch);
    next.reachedStep = Math.min(7, Math.max(draft.reachedStep, reachedStep));
    store.drafts.set(id, next);
    return respond(next);
  },
  deleteDraft: async (id) => {
    store.drafts.delete(id);
    return respond(null);
  },
  testDraftSignIn: async ({ draftId, secret, ...signIn }) => {
    const draft = findDraft(draftId);
    if (signIn.method === "oauth_client_credentials" && !signIn.loginUrl.startsWith("https://")) {
      throw new RejectedError("The login address must start with https://");
    }
    draft.signIn = { ...signIn, secret: savedSecret(secret, signIn.secretExpiresOn) };
    return respond(draft);
  },
  sendSignInInvite: async ({ draftId, email }) => {
    findDraft(draftId);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new RejectedError("That email address isn't valid.");
    return respond({ email, expiresAt: new Date(Date.now() + 72 * 3_600_000).toISOString() });
  },
  uploadProductMatches: async ({ draftId, file }) => {
    const draft = findDraft(draftId);
    if (!/\.(csv|txt)$/i.test(file.name)) {
      throw new RejectedError("Save the spreadsheet as a CSV file, then upload it.");
    }
    const result = matchRows(draft, await readText(file));
    return respond({ draft, ...result });
  },
  copyProductMatches: async ({ draftId }) => {
    const draft = findDraft(draftId);
    const source = findType(draft.typeId).copySource;
    const codes = source ? productMatchFixtures[source.connectionId] : undefined;
    if (!codes) throw new RejectedError("There is no connection to copy from yet.");
    const matched: ProductMatchResult["matched"] = [];
    for (const p of draft.products) {
      const erpCode = codes[p.code];
      if (erpCode) {
        p.erpCode = erpCode;
        matched.push({ productId: p.productId, erpCode });
      }
    }
    return respond({ draft, matched, skippedRows: 0 });
  },
  dryRun: async (draftId) => respond(dryRunOf(findDraft(draftId))),
  goLive: async (draftId) => {
    const draft = findDraft(draftId);
    if (!draft.name || !draft.address || !draft.environment) {
      throw new RejectedError("Name and address are missing. Go back to step 2.");
    }
    if (dryRunOf(draft).checks.some((c) => c.outcome === "failed")) {
      throw new RejectedError("Fix the failed checks before going live.");
    }
    const detail = connectionFromDraft(draft);
    store.connections.push(detail);
    store.drafts.delete(draftId);
    return respond(detail);
  },
};

export const connectionsApi: ConnectionsApi = fixtureConnectionsApi;
