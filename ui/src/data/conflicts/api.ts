/*
 * Conflicts: one method per operator GraphQL operation. `fixtureConflictsApi` serves the
 * fictional samples from an in-memory store; `graphqlApi` (see bottom) calls the real
 * operator API, selected by `VITE_DATA_SOURCE` (see `../dataSource`) — same pattern as
 * `data/subsidiaries/api.ts`.
 */
import {
  ASSIGN_CONFLICT_MUTATION,
  BULK_RESOLVE_CONFLICTS_MUTATION,
  BULK_RETRY_CONFLICTS_MUTATION,
  CONNECTION_INCIDENTS_QUERY,
  CONFLICT_GROUPS_QUERY,
  ERP_INSTANCES_QUERY,
  OPERATOR_ORDERS_QUERY,
  RESELLERS_QUERY,
  RESOLVED_CONFLICT_GROUPS_QUERY,
  SUBSIDIARIES_QUERY,
  type ConflictActionOutcome,
  type ConflictGroup as GqlConflictGroup,
  type ConnectionIncident as GqlConnectionIncident,
} from "@/api/queries/admin";
import { graphqlRequest } from "@/api/client";
import { getIdToken, getUsername } from "@/auth/AuthContext";
import { usesGraphql } from "@/data/dataSource";
import { plural } from "@/lib/format";
import { NotFoundError, RejectedError, respond } from "../client";
import { currentUser } from "../fixtures/erpTypes";
import { FIXTURE_NOW } from "../orders/fixtures";
import type { Id } from "../types";
import { buildConflictFixtures, incidentFixtures } from "./fixtures";
import type {
  ChoiceKind,
  ConflictBoard,
  ConflictChoice,
  ConflictGroup,
  ConflictType,
  ConnectionIncident,
  ResolveInput,
  Severity,
} from "./types";

export interface ConflictsApi {
  board: () => Promise<ConflictBoard>;
  assignToMe: (groupId: Id) => Promise<ConflictGroup>;
  /** Carries out one of the group's choices for every order in it. */
  resolve: (input: ResolveInput) => Promise<ConflictGroup>;
}

const MAX_NOTE = 500;

// ---------- Fixture implementation ----------

const store = { groups: buildConflictFixtures() };

function find(id: Id): ConflictGroup {
  const g = store.groups.find((x) => x.id === id);
  if (!g) throw new NotFoundError("Conflict group");
  return g;
}

export const fixtureConflictsApi: ConflictsApi = {
  board: () =>
    respond<ConflictBoard>({
      asOf: FIXTURE_NOW,
      me: currentUser.name,
      groups: store.groups,
      incidents: incidentFixtures,
    }),

  assignToMe: async (groupId) => {
    const g = find(groupId);
    if (g.state === "resolved") throw new RejectedError("This conflict is already resolved.");
    g.owner = currentUser.name;
    return respond(g);
  },

  resolve: async ({ group: { id: groupId }, choiceId, note }) => {
    const g = find(groupId);
    if (g.state === "resolved") throw new RejectedError("This conflict is already resolved.");
    if (g.outcome?.waitingForApproval) {
      throw new RejectedError("This decision is waiting for an Admin to approve.");
    }
    const choice = g.choices.find((c) => c.id === choiceId);
    if (!choice) throw new NotFoundError("Choice");
    const trimmed = note?.trim().slice(0, MAX_NOTE);

    const summary =
      choice.kind === "approval"
        ? "Waiting for an Admin to approve"
        : choice.kind === "wait"
          ? `In review: ${choice.label}. ${choice.effect}`
          : `Resolved: ${choice.label}. Saved on each order's history.`;
    g.state = choice.kind === "resolve" ? "resolved" : "in_review";
    g.owner ??= currentUser.name;
    g.outcome = {
      choiceId,
      summary,
      by: currentUser.name,
      at: new Date().toISOString(),
      note: trimmed ?? null,
      waitingForApproval: choice.kind === "approval",
    };
    return respond(g);
  },
};

// ---------- GraphQL implementation ----------

function request<TData>(query: string, variables: Record<string, unknown> = {}): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

type Resolution = "ACCEPT_ERP" | "ACCEPT_RESELLER" | "DISMISS" | "RETRY";

// Generic choices per cause (ticket text): Retry/Accept ERP/Accept Reseller/Dismiss,
// every one of them a plain wrapper over `bulkResolveConflicts`/`bulkRetryConflicts` —
// `choice.id` IS the backend `resolution` string (or the sentinel "RETRY"), so `resolve`
// below needs no separate lookup table. Approval-gating itself is decided server-side
// (`resolutionNeedsApproval`, BE-06) — `kind: "approval"` here is only the pre-submit
// hint; the real outcome always comes from the mutation's own per-id status.
const CHOICE_TEMPLATES: Record<
  ConflictType,
  readonly [label: string, effect: string, verb: string, resolution: Resolution, kind: ChoiceKind][]
> = {
  customer_on_hold: [
    ["Retry now", "Resends once the hold is lifted in the ERP.", "Retry", "RETRY", "wait"],
    ["Dismiss", "Leaves the order as is. No further automatic retries.", "Dismiss", "DISMISS", "resolve"],
  ],
  product_not_found: [
    ["Retry now", "Resends once the product exists or is matched in the ERP.", "Retry", "RETRY", "wait"],
    ["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"],
  ],
  price_mismatch: [
    [
      "Use the ERP price",
      "Resends, accepting the ERP's price.",
      "Accept ERP price for",
      "ACCEPT_ERP",
      "resolve",
    ],
    [
      "Honour the reseller's price",
      "Overrides with the reseller's price. An Admin has to approve it.",
      "Ask for approval on",
      "ACCEPT_RESELLER",
      "approval",
    ],
    ["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"],
  ],
  address_problem: [
    ["Retry now", "Resends once the address is corrected.", "Retry", "RETRY", "wait"],
    ["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"],
  ],
  duplicate_order: [["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"]],
  erp_unreachable: [
    ["Retry now", "Resends now that the connection has answered again.", "Retry", "RETRY", "wait"],
    ["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"],
  ],
  other: [
    [
      "Use the ERP's value",
      "Resends, accepting the ERP's value.",
      "Accept ERP value for",
      "ACCEPT_ERP",
      "resolve",
    ],
    [
      "Use the reseller's value",
      "Overrides with the reseller's value. An Admin has to approve it.",
      "Ask for approval on",
      "ACCEPT_RESELLER",
      "approval",
    ],
    ["Retry now", "Resends as is.", "Retry", "RETRY", "wait"],
    ["Dismiss", "Leaves the order as is.", "Dismiss", "DISMISS", "resolve"],
  ],
};

function toChoices(category: ConflictType, orderCount: number): ConflictChoice[] {
  return CHOICE_TEMPLATES[category].map(([label, effect, verb, resolution, kind]) => ({
    id: resolution,
    label,
    effect,
    action: `${verb} ${plural(orderCount, "order")}`,
    kind,
  }));
}

const CATEGORY_TO_TYPE: Record<string, ConflictType> = {
  CUSTOMER_ON_HOLD: "customer_on_hold",
  PRODUCT_NOT_FOUND: "product_not_found",
  PRICE_MISMATCH: "price_mismatch",
  ADDRESS_PROBLEM: "address_problem",
  DUPLICATE_ORDER: "duplicate_order",
  ERP_UNREACHABLE: "erp_unreachable",
  OTHER: "other",
};

const SEVERITY_TO_LOWER: Record<string, Severity> = { HIGH: "high", MEDIUM: "medium", LOW: "low" };

interface NameMaps {
  subsidiaries: Map<string, string>;
  connections: Map<string, string>;
  orders: Map<string, { number: string; resellerName: string }>;
}

// ponytail: reuses the existing, unfiltered `orders`/`subsidiaries`/`erpInstances`/
// `resellers` queries rather than adding a by-ids lookup — fine at this console's scale
// (same tradeoff `data/subsidiaries/api.ts` already makes); split out a lean query if
// the orders list ever gets big enough for this to matter.
async function loadNameMaps(): Promise<NameMaps> {
  const [{ subsidiaries }, { erpInstances }, { orders }, { resellers }] = await Promise.all([
    request<{ subsidiaries: { subsidiaryId: string; name: string }[] }>(SUBSIDIARIES_QUERY),
    request<{ erpInstances: { erpInstanceId: string; label: string }[] }>(ERP_INSTANCES_QUERY),
    request<{ orders: { orderId: string; clientReference: string; tenantId: string }[] }>(
      OPERATOR_ORDERS_QUERY,
    ),
    request<{ resellers: { tenantId: string; name: string }[] }>(RESELLERS_QUERY),
  ]);
  const resellerName = new Map(resellers.map((r) => [r.tenantId, r.name]));
  return {
    subsidiaries: new Map(subsidiaries.map((s) => [s.subsidiaryId, s.name])),
    connections: new Map(erpInstances.map((c) => [c.erpInstanceId, c.label])),
    orders: new Map(
      orders.map((o) => [
        o.orderId,
        { number: o.clientReference || o.orderId, resellerName: resellerName.get(o.tenantId) ?? o.tenantId },
      ]),
    ),
  };
}

const SHOWN_ORDERS = 5;

function toGroup(g: GqlConflictGroup, names: NameMaps): ConflictGroup {
  const type = CATEGORY_TO_TYPE[g.category] ?? "other";
  return {
    id: g.groupId,
    title: g.label,
    type,
    subsidiary: { id: g.subsidiaryId, name: names.subsidiaries.get(g.subsidiaryId) ?? g.subsidiaryId },
    connection: { id: g.erpInstanceId, name: names.connections.get(g.erpInstanceId) ?? g.erpInstanceId },
    orderCount: g.orderCount,
    conflictIds: g.conflictIds,
    severity: SEVERITY_TO_LOWER[g.severity] ?? "medium",
    dueAt: g.slaDueAt,
    owner: g.owner,
    explanation: g.label,
    erpSaid: g.reason,
    // No reseller quote or AI hint on the real backend for a whole group (a per-conflict
    // `conflictExplanation` query exists, but calling it for every group on every board
    // load is an N+1 this console's scale doesn't need yet) — left honestly empty rather
    // than fabricated. ponytail: wire `conflictExplanation` in as a per-group "AI hint"
    // if that N+1 ever matters enough to pay for.
    quote: null,
    aiHint: null,
    orders: g.conflicts.slice(0, SHOWN_ORDERS).map((c) => {
      const order = names.orders.get(c.orderId);
      return {
        orderId: c.orderId,
        number: order?.number ?? c.orderId,
        resellerName: order?.resellerName ?? "",
      };
    }),
    choices: toChoices(type, g.orderCount),
    state: g.waitingForApproval ? "in_review" : "open",
    outcome: null,
  };
}

const RESOLUTION_LABEL: Record<string, string> = {
  ACCEPT_ERP: "Used the ERP's value",
  ACCEPT_RESELLER: "Used the reseller's value",
  DISMISS: "Dismissed",
};

/** BE-22: shapes a `resolvedConflictGroups` group for the Resolved tab. Built on top of
 * `toGroup` (same name/subsidiary/connection/order mapping) with `choices`/`state`/
 * `outcome` replaced by the group's own real resolution history, rather than the open
 * group's unresolved choice list - a resolved group offers nothing left to decide. */
function toResolvedGroup(g: GqlConflictGroup, names: NameMaps): ConflictGroup {
  const base = toGroup(g, names);
  const latest = [...g.conflicts].sort((a, b) => (b.resolvedAt ?? "").localeCompare(a.resolvedAt ?? ""))[0];
  const summary = latest?.resolution
    ? `${RESOLUTION_LABEL[latest.resolution] ?? latest.resolution}. Saved on each order's history.`
    : "Delivered on a later attempt.";
  return {
    ...base,
    choices: [],
    state: "resolved",
    outcome: latest
      ? {
          choiceId: latest.resolution ?? "RETRY",
          summary,
          by: latest.resolvedBy ?? "System",
          at: latest.resolvedAt ?? new Date().toISOString(),
          note: latest.resolutionNote || null,
          waitingForApproval: false,
        }
      : null,
  };
}

function toIncident(i: GqlConnectionIncident, names: NameMaps): ConnectionIncident {
  return {
    connection: { id: i.erpInstanceId, name: names.connections.get(i.erpInstanceId) ?? i.erpInstanceLabel },
    problem: i.health === "unreachable" ? "unreachable" : "cant_sign_in",
    waitingOrders: i.waitingOrders,
  };
}

/** Builds the new `state`/`outcome` for a group from a bulk action's per-id outcomes,
 * the same way `fixtureConflictsApi.resolve` synthesizes them — needed because a fully
 * resolved group no longer comes back from `conflictGroups` to re-fetch. */
function applyOutcome(
  group: ConflictGroup,
  choiceId: Id,
  outcomes: ConflictActionOutcome[],
  note: string,
): ConflictGroup {
  const choice = group.choices.find((c) => c.id === choiceId);
  const failures = outcomes.filter((o) => o.status === "FAILED");
  if (failures.length > 0 && failures.length === outcomes.length) {
    throw new RejectedError(failures[0]?.error ?? "Couldn't do this.");
  }
  const waitingForApproval = outcomes.some((o) => o.status === "WAITING_FOR_APPROVAL");
  const resolved = outcomes.every((o) => o.status === "RESOLVED" || o.status === "DISMISSED");
  const summary = waitingForApproval
    ? "Waiting for an Admin to approve"
    : resolved
      ? `Resolved: ${choice?.label ?? choiceId}. Saved on each order's history.`
      : `In review: ${choice?.label ?? choiceId}. ${choice?.effect ?? ""}`.trim();
  return {
    ...group,
    state: resolved ? "resolved" : "in_review",
    owner: group.owner ?? getUsername(),
    outcome: {
      choiceId,
      summary,
      by: getUsername() ?? "",
      at: new Date().toISOString(),
      note: note || null,
      waitingForApproval,
    },
  };
}

export const graphqlApi: ConflictsApi = {
  board: async () => {
    const [{ conflictGroups }, { resolvedConflictGroups }, { connectionIncidents }, names] =
      await Promise.all([
        request<{ conflictGroups: GqlConflictGroup[] }>(CONFLICT_GROUPS_QUERY),
        request<{ resolvedConflictGroups: GqlConflictGroup[] }>(RESOLVED_CONFLICT_GROUPS_QUERY),
        request<{ connectionIncidents: GqlConnectionIncident[] }>(CONNECTION_INCIDENTS_QUERY),
        loadNameMaps(),
      ]);
    return {
      asOf: new Date().toISOString(),
      me: getUsername() ?? "",
      groups: [
        ...conflictGroups.map((g) => toGroup(g, names)),
        ...resolvedConflictGroups.map((g) => toResolvedGroup(g, names)),
      ],
      incidents: connectionIncidents.map((i) => toIncident(i, names)),
    };
  },

  // No bulk-assign mutation exists on the real backend (BE-06's AC doesn't ask for
  // one) — loops the existing per-conflict `assignConflict` across the group's members.
  assignToMe: async (groupId) => {
    const board = await graphqlApi.board();
    const group = board.groups.find((g) => g.id === groupId);
    if (!group) throw new NotFoundError("Conflict group");
    if (group.state === "resolved") throw new RejectedError("This conflict is already resolved.");
    await Promise.all(
      group.conflictIds.map((conflictId) => request(ASSIGN_CONFLICT_MUTATION, { conflictId })),
    );
    return { ...group, owner: getUsername() ?? group.owner };
  },

  resolve: async ({ group, choiceId, note }) => {
    const trimmed = (note ?? "").trim().slice(0, MAX_NOTE);
    if (choiceId === "RETRY") {
      const { bulkRetryConflicts } = await request<{ bulkRetryConflicts: ConflictActionOutcome[] }>(
        BULK_RETRY_CONFLICTS_MUTATION,
        { conflictIds: group.conflictIds },
      );
      return applyOutcome(group, choiceId, bulkRetryConflicts, trimmed);
    }
    const { bulkResolveConflicts } = await request<{ bulkResolveConflicts: ConflictActionOutcome[] }>(
      BULK_RESOLVE_CONFLICTS_MUTATION,
      { conflictIds: group.conflictIds, resolution: choiceId, note: trimmed },
    );
    return applyOutcome(group, choiceId, bulkResolveConflicts, trimmed);
  },
};

export const conflictsApi: ConflictsApi = usesGraphql ? graphqlApi : fixtureConflictsApi;
