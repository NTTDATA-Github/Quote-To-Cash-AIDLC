/*
 * ERP connections and the Connect wizard. `fixtureConnectionsApi` serves the fictional
 * demo connections from an in-memory store (so changes to them survive until the page is
 * reloaded), merged with any real `ErpInstance` the backend already knows about.
 * Secrets go in and never come out: the store keeps only their last 4 characters.
 *
 * The Connect wizard's own draft state (BE-05) and "Go live" (BE-25) are never fixture —
 * they always call the real operator GraphQL API, same reasoning as
 * `proposeConnectionChange`/`addProposedChange` below (BE-02): a draft has to survive a
 * reload or a second browser, and going live has to create something that is still there
 * after the page is reloaded.
 */
import { graphqlRequest } from "@/api/client";
import {
  APPLY_CONNECTION_FIELD_OVERRIDE_MUTATION,
  CONNECTION_DRAFT_QUERY,
  CONNECTION_INSTANCES_QUERY,
  type ConnectionDraftReply,
  type ConnectionInstanceReply,
  type ConnectionOverrideReply,
  CREATE_CONNECTION_DRAFT_MUTATION,
  CREATE_CONNECTION_FROM_DRAFT_MUTATION,
  DELETE_CONNECTION_DRAFT_MUTATION,
  DRY_RUN_CONNECTION_DRAFT_MUTATION,
  type DryRunResultReply,
  PROPOSE_CONNECTION_FIELD_OVERRIDE_MUTATION,
  SAVE_CONNECTION_DRAFT_MUTATION,
  TEST_CONNECTION_DRAFT_SIGN_IN_MUTATION,
} from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { NotFoundError, RejectedError, respond } from "@/data/client";
import type { ConnectionHealth, Id } from "@/data/types";
import {
  connectionFixtures,
  currentOperatorName,
  rejectedSecretFixtures,
  wizardErpTypeFixtures,
} from "./fixtures";
import { deriveHealth, runChecks, toSummary } from "./rules";
import type {
  ChatTurn,
  CheckKind,
  CheckOutcome,
  ConnectionChangeProposal,
  ConnectionChatReply,
  ConnectionDetail,
  ConnectionDraft,
  ConnectionSubsidiary,
  ConnectionSummary,
  DraftPatch,
  DraftSignIn,
  DryRunCheck,
  DryRunResult,
  Environment,
  OwnChange,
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
  updateOwnChange: (input: {
    connectionId: Id;
    changeId: Id;
    description: string;
  }) => Promise<ConnectionDetail>;
  removeOwnChange: (input: { connectionId: Id; changeId: Id }) => Promise<ConnectionDetail>;
  /** Sends the conversation so far plus a new message to the real connection-override chat
   * extraction (BE-02); returns a proposed override to review, or (when it couldn't
   * confidently produce one) a clarifying question — never both, never a free-text echo. */
  proposeConnectionChange: (input: {
    connectionId: Id;
    request: string;
    history: ChatTurn[];
  }) => Promise<ConnectionChatReply>;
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
    input: { draftId: Id; secret: string } & Pick<
      DraftSignIn,
      "method" | "loginUrl" | "appId" | "database" | "secretExpiresOn"
    >,
  ) => Promise<ConnectionDraft>;
  sendSignInInvite: (input: { draftId: Id; email: string }) => Promise<SignInInvite>;
  dryRun: (draftId: Id) => Promise<DryRunResult>;
  /** Creates the connection from the draft and starts sending real orders. */
  goLive: (draftId: Id) => Promise<ConnectionDetail>;
}

// ---------- Fixture implementation ----------

const store = {
  connections: structuredClone(connectionFixtures),
  rejectedSecrets: new Set(rejectedSecretFixtures),
};

const nowIso = () => new Date().toISOString();

function findConnection(id: Id): ConnectionDetail {
  const found = store.connections.find((c) => c.id === id);
  if (!found) throw new NotFoundError("Connection");
  return found;
}

function findType(id: Id): WizardErpType {
  const found = wizardErpTypeFixtures.find((t) => t.id === id);
  if (!found) throw new NotFoundError("ERP type");
  return found;
}

/** The real backend's `erp_type` is `normalize_erp_type(typeId)` — upper-cased, hyphens
 * kept (`"sap-s4"` -> `"SAP-S4"`). Reversed here to recover the wizard's own type info
 * for a connection the backend, not a fixture, created. */
function typeForErpType(erpType: string): WizardErpType | undefined {
  return wizardErpTypeFixtures.find((t) => t.id.toUpperCase() === erpType);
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

/**
 * BE-18: the engine's own dry run (never `poc/`'s) — checks this erp_type's real mapping
 * against a fixed sample order, no network (no connection exists yet for a draft). The
 * draft-only concerns the backend never sees (which subsidiaries use it is wizard state,
 * never sent before go-live) are shown alongside those, not instead of them, so the same
 * gate `goLive` checks below always agrees with what this screen shows.
 */
async function realDryRun(draft: ConnectionDraft): Promise<DryRunResult> {
  const data = await gqlRequest<{ dryRunConnectionDraft: DryRunResultReply }>(
    DRY_RUN_CONNECTION_DRAFT_MUTATION,
    { erpType: draft.typeId, address: draft.address },
  );
  const backend = data.dryRunConnectionDraft;

  const checks: DryRunCheck[] = [];
  if (!draft.signIn.secret) {
    checks.push({
      label: "We can't sign in yet. Save and test sign-in first.",
      outcome: "failed",
      fixStep: 3,
    });
  }
  if (draft.subsidiaries.length === 0) {
    checks.push({ label: "No subsidiary uses this connection yet.", outcome: "failed", fixStep: 4 });
  }
  for (const c of backend.checks) {
    checks.push({ label: c.label, outcome: c.outcome as DryRunCheck["outcome"] });
  }
  return { checks, receives: backend.receives, request: backend.request };
}

/** Maps a real, backend-persisted `ErpInstance` — one `register`-ed through "Go live"
 * (BE-25) or through any other path (the Request Tester, a future admin tool) — to this
 * screen's own shape. `requestLimit`/`polling` have no backend model at all yet (BE-25's
 * scope is creating and showing the connection, not operating it), so they get the same
 * defaults a brand-new connection always starts with. */
function realInstanceToDetail(c: ConnectionInstanceReply): ConnectionDetail {
  const type = typeForErpType(c.erpType);
  const secretInfo = c.secretInfo;
  const checks = c.checks.map((ch) => ({
    kind: ch.kind as CheckKind,
    outcome: ch.outcome as CheckOutcome,
    at: ch.at,
    ...(ch.answerMs !== null ? { answerMs: ch.answerMs } : {}),
    ...(ch.note !== null ? { note: ch.note } : {}),
  }));
  const checksRunAt = checks.reduce(
    (latest, ch) => (ch.at && ch.at > latest ? ch.at : latest),
    c.since ?? nowIso(),
  );
  return {
    id: c.erpInstanceId,
    name: c.label,
    typeId: type?.id ?? c.erpType.toLowerCase(),
    typeName: type?.name ?? c.erpType,
    typeShortName: type?.shortName ?? c.erpType,
    typeVersion: c.typeVersion,
    environment: c.environment === "sandbox" ? "sandbox" : "production",
    live: true,
    paused: c.status === "PAUSED",
    health: c.health as ConnectionHealth,
    since: c.since,
    address: c.baseUrl.replace(/^https:\/\//, "").replace(/\/$/, ""),
    sapClient: null,
    timeoutSeconds: c.timeoutSeconds ?? 45,
    signIn: {
      method: "password",
      loginUrl: null,
      appId: c.credentials.appId ?? "",
      secret: secretInfo
        ? {
            savedAt: secretInfo.savedAt,
            savedBy: secretInfo.savedBy,
            savedByYou: true,
            last4: secretInfo.last4 ?? "",
            expiresOn: null,
          }
        : null,
    },
    checks,
    checksRunAt,
    ownChanges: c.ownChanges.map((o): OwnChange => ({
      id: o.id,
      kind: o.kind as OwnChange["kind"],
      description: o.description,
      state: o.state as OwnChange["state"],
      addedAt: o.updatedAt,
      addedBy: o.updatedBy,
    })),
    subsidiaries: [],
    requestLimit: { maxConcurrent: 4, inUse: 0 },
    polling: { openOrders: 0, batchSize: 50, everyMinutes: 15, olderThanDays: 14, olderEveryHours: 2 },
  };
}

/** Real connections, merged into the demo fixtures (BE-25's natural companion: without
 * this, a connection "Go live" just created would never show up again after a reload).
 * Swallows a network/GraphQL failure — most of this app runs happily on fixtures alone
 * with no backend reachable at all, and the handful of real connections this can add are
 * never the only way to see this list. */
async function fetchRealConnections(): Promise<ConnectionInstanceReply[]> {
  try {
    const data = await gqlRequest<{ erpInstances: ConnectionInstanceReply[] }>(
      CONNECTION_INSTANCES_QUERY,
      {},
    );
    return data.erpInstances;
  } catch {
    return [];
  }
}

export const fixtureConnectionsApi: ConnectionsApi = {
  connections: async () => {
    const real = await fetchRealConnections();
    return respond([
      ...store.connections.map(toSummary),
      ...real.map((c) => toSummary(realInstanceToDetail(c))),
    ]);
  },
  connection: async (id) => {
    const found = store.connections.find((c) => c.id === id);
    if (found) return respond(found);
    const real = (await fetchRealConnections()).find((c) => c.erpInstanceId === id);
    if (!real) throw new NotFoundError("Connection");
    return respond(realInstanceToDetail(real));
  },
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

  connectionDraft: async (id) => {
    const data = await gqlRequest<{ connectionDraft: ConnectionDraftReply | null }>(CONNECTION_DRAFT_QUERY, {
      draftId: id,
    });
    if (!data.connectionDraft) throw new NotFoundError("This setup");
    return respond(fromDraftReply(data.connectionDraft));
  },
  createDraft: async ({ typeId }) => {
    findType(typeId);
    const data = await gqlRequest<{ createConnectionDraft: ConnectionDraftReply }>(
      CREATE_CONNECTION_DRAFT_MUTATION,
      { typeId },
    );
    return respond(fromDraftReply(data.createConnectionDraft));
  },
  saveDraft: async ({ id, patch, reachedStep }) => {
    if (patch.typeId !== undefined) findType(patch.typeId);
    const data = await gqlRequest<{ saveConnectionDraft: ConnectionDraftReply }>(
      SAVE_CONNECTION_DRAFT_MUTATION,
      {
        draftId: id,
        patch: {
          typeId: patch.typeId,
          name: patch.name,
          address: patch.address,
          environment: patch.environment,
          signIn: patch.signIn,
          subsidiaries: patch.subsidiaries,
          mapping: patch.mapping,
        },
        reachedStep,
      },
    );
    return respond(fromDraftReply(data.saveConnectionDraft));
  },
  deleteDraft: async (id) => {
    await gqlRequest<{ deleteConnectionDraft: boolean }>(DELETE_CONNECTION_DRAFT_MUTATION, { draftId: id });
    return respond(null);
  },
  testDraftSignIn: async ({ draftId, secret, ...signIn }) => {
    const data = await gqlRequest<{ testConnectionDraftSignIn: ConnectionDraftReply }>(
      TEST_CONNECTION_DRAFT_SIGN_IN_MUTATION,
      { draftId, secret, ...signIn },
    );
    return respond(fromDraftReply(data.testConnectionDraftSignIn));
  },
  sendSignInInvite: async ({ email }) => {
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw new RejectedError("That email address isn't valid.");
    return respond({ email, expiresAt: new Date(Date.now() + 72 * 3_600_000).toISOString() });
  },
  dryRun: async (draftId) => {
    const data = await gqlRequest<{ connectionDraft: ConnectionDraftReply | null }>(CONNECTION_DRAFT_QUERY, {
      draftId,
    });
    if (!data.connectionDraft) throw new NotFoundError("This setup");
    return realDryRun(fromDraftReply(data.connectionDraft));
  },
  goLive: async (draftId) => {
    const data = await gqlRequest<{ createConnectionFromDraft: ConnectionInstanceReply }>(
      CREATE_CONNECTION_FROM_DRAFT_MUTATION,
      { draftId },
    );
    return respond(realInstanceToDetail(data.createConnectionFromDraft));
  },
};

function fromDraftReply(d: ConnectionDraftReply): ConnectionDraft {
  const secretInfo = d.secretInfo;
  return {
    id: d.draftId,
    typeId: d.typeId,
    reachedStep: d.reachedStep,
    name: d.name,
    address: d.address,
    environment: (d.environment as Environment | null) ?? null,
    signIn: {
      method: d.signIn.method as DraftSignIn["method"],
      loginUrl: d.signIn.loginUrl,
      appId: d.signIn.appId,
      database: d.signIn.database ?? null,
      secret: secretInfo
        ? {
            savedAt: secretInfo.savedAt,
            savedBy: secretInfo.savedBy,
            savedByYou: true,
            last4: secretInfo.last4 ?? "",
            expiresOn: d.signIn.secretExpiresOn,
          }
        : null,
      secretExpiresOn: d.signIn.secretExpiresOn,
    },
    subsidiaries: d.subsidiaries as ConnectionSubsidiary[],
    mapping: d.mapping as ConnectionDraft["mapping"],
  };
}

export const connectionsApi: ConnectionsApi = fixtureConnectionsApi;
