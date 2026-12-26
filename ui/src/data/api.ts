/*
 * The one door between screens and data. Each method becomes one operator GraphQL
 * operation when its backend lands; until then `fixtureApi` serves fictional samples
 * from an in-memory store, so edits survive until the page is reloaded.
 *
 * `consoleCounts` is the one exception (BE-35), same carve-out `mapping/api.ts`'s
 * `chat()` already established: it always calls the real `openConflictCount` query,
 * never the fixture's hardcoded `135` below.
 */
import { graphqlRequest } from "@/api/client";
import { OPEN_CONFLICT_COUNT_QUERY } from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { evaluateStatusRules } from "./fixtures/engine";
import { errorFixtures } from "./fixtures/errorRules";
import * as erpFx from "./fixtures/erpTypes";
import { statusRuleFixtures } from "./fixtures/statusRules";
import { newId } from "@/lib/ids";
import { NotFoundError, RejectedError, respond } from "./client";
import type {
  AssistantDraft,
  ConsoleCounts,
  CurrentUser,
  ErpTypeDetail,
  ErpTypeSummary,
  ErrorRule,
  ErrorRuleInput,
  ErrorSettings,
  Id,
  StatusRule,
  StatusRuleSet,
  StatusTrial,
} from "./types";

export interface VersionRef {
  typeId: Id;
  version: number;
}

export interface StatusRulesRef extends VersionRef {
  /** Include this connection's own rules, checked first. */
  connectionId?: Id;
}

export interface Api {
  currentUser: () => Promise<CurrentUser>;
  consoleCounts: () => Promise<ConsoleCounts>;
  erpTypes: () => Promise<ErpTypeSummary[]>;
  erpType: (id: Id) => Promise<ErpTypeDetail>;
  /** The one assistant draft awaiting review (FE-08) — a type that has never gone live. */
  erpTypeAssistantDraft: () => Promise<AssistantDraft>;

  statusRules: (ref: StatusRulesRef) => Promise<StatusRuleSet>;
  /** Evaluates rules (saved or not) against values, like the engine does for a real answer. */
  tryStatusRules: (input: { rules: StatusRule[]; values: Record<string, string> }) => Promise<StatusTrial>;
  saveStatusRules: (input: StatusRulesRef & { rules: StatusRule[] }) => Promise<StatusRuleSet>;

  errorSettings: (ref: VersionRef) => Promise<ErrorSettings>;
  saveErrorRule: (input: VersionRef & { ruleId?: Id; rule: ErrorRuleInput }) => Promise<ErrorSettings>;
}

// ---------- Fixture implementation ----------

const store = {
  status: structuredClone(statusRuleFixtures),
  errors: structuredClone(errorFixtures),
};

function typeDetail(typeId: Id): ErpTypeDetail {
  const found = erpFx.erpTypeDetails[typeId];
  if (!found) throw new NotFoundError("ERP type");
  return found;
}

/** Only an open draft can be changed. */
function assertEditable({ typeId, version }: VersionRef) {
  const v = typeDetail(typeId).versions.find((x) => x.version === version);
  if (!v) throw new NotFoundError(`Version ${version}`);
  if (v.state === "live" || v.state === "retired") {
    throw new RejectedError(`v${version} is ${v.state} and can't be changed. Edit the draft instead.`);
  }
}

function statusSet({ typeId, version, connectionId }: StatusRulesRef): StatusRuleSet {
  const fx = store.status[typeId];
  const typeRules = fx?.byVersion[version];
  if (!fx || !typeRules) throw new NotFoundError("Status rules");
  const own = connectionId ? fx.byConnection[connectionId] : undefined;
  if (connectionId && !own) throw new NotFoundError("Connection rules");
  return {
    typeId,
    version,
    connection: own?.connection ?? null,
    connectionsWithOwnRules: Object.values(fx.byConnection).map((c) => c.connection),
    fields: fx.fields,
    sample: fx.sample,
    rules: [...(own?.rules ?? []), ...typeRules],
  };
}

function errorSet({ typeId, version }: VersionRef): ErrorSettings {
  const fx = store.errors[typeId];
  if (!fx) throw new NotFoundError("Error rules");
  typeDetail(typeId);
  return { typeId, version, rules: fx.rules, retry: fx.retry };
}

async function openConflictCount(): Promise<ConsoleCounts> {
  const data = await graphqlRequest<{ openConflictCount: number }>(
    "operator",
    OPEN_CONFLICT_COUNT_QUERY,
    {},
    getIdToken(),
  );
  return { openConflicts: data.openConflictCount };
}

export const fixtureApi: Api = {
  currentUser: () => respond(erpFx.currentUser),
  consoleCounts: openConflictCount,
  erpTypes: () => respond(erpFx.erpTypes),
  erpType: async (id) => respond(typeDetail(id)),
  erpTypeAssistantDraft: () => respond(erpFx.erpTypeAssistantDraft),

  statusRules: async (ref) => respond(statusSet(ref)),
  tryStatusRules: async ({ rules, values }) => respond(evaluateStatusRules(rules, values)),
  saveStatusRules: async ({ rules, ...ref }) => {
    assertEditable(ref);
    const fx = store.status[ref.typeId];
    if (!fx) throw new NotFoundError("Status rules");
    fx.byVersion[ref.version] = rules.filter((r) => r.scope.kind === "type");
    const own = ref.connectionId ? fx.byConnection[ref.connectionId] : undefined;
    if (own) own.rules = rules.filter((r) => r.scope.kind === "connection");
    return respond(statusSet(ref));
  },

  errorSettings: async (ref) => respond(errorSet(ref)),
  saveErrorRule: async ({ ruleId, rule, ...ref }) => {
    assertEditable(ref);
    const fx = store.errors[ref.typeId];
    if (!fx) throw new NotFoundError("Error rules");
    if (ruleId) {
      const i = fx.rules.findIndex((r) => r.id === ruleId);
      const existing = fx.rules[i];
      if (!existing) throw new NotFoundError("Error rule");
      if (existing.builtIn) throw new RejectedError("Built-in rules can't be changed.");
      fx.rules[i] = { ...existing, ...rule };
    } else {
      const added: ErrorRule = { ...rule, id: newId("error-rule"), builtIn: false };
      // New rules go before the built-in safety rules at the end.
      const firstTrailingBuiltIn = fx.rules.findLastIndex((r) => !r.builtIn) + 1;
      fx.rules.splice(firstTrailingBuiltIn, 0, added);
    }
    return respond(errorSet(ref));
  },
};

export const api: Api = fixtureApi;
