/*
 * Conflicts: one method per future operator GraphQL operation. `fixtureConflictsApi` serves
 * the fictional samples from an in-memory store until the backend lands.
 */
import { NotFoundError, RejectedError, respond } from "../client";
import { currentUser } from "../fixtures/erpTypes";
import { FIXTURE_NOW } from "../orders/fixtures";
import type { Id } from "../types";
import { buildConflictFixtures, incidentFixtures } from "./fixtures";
import type { ConflictBoard, ConflictGroup, ResolveInput } from "./types";

export interface ConflictsApi {
  board: () => Promise<ConflictBoard>;
  assignToMe: (groupId: Id) => Promise<ConflictGroup>;
  /** Carries out one of the group's choices for every order in it. */
  resolve: (input: ResolveInput) => Promise<ConflictGroup>;
}

const MAX_NOTE = 500;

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

  resolve: async ({ groupId, choiceId, note }) => {
    const g = find(groupId);
    if (g.state === "resolved") throw new RejectedError("This conflict is already resolved.");
    if (g.outcome?.waitingForApproval) throw new RejectedError("This decision is waiting for an Admin to approve.");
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
      note: trimmed ? trimmed : null,
      waitingForApproval: choice.kind === "approval",
    };
    return respond(g);
  },
};

export const conflictsApi: ConflictsApi = fixtureConflictsApi;
