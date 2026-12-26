/*
 * Field mapping operations. Each becomes one operator GraphQL operation when its backend
 * lands; until then `fixtureMappingApi` serves fictional samples from an in-memory store.
 *
 * `chat`/`applyChatChange` are the one exception (BE-13): they always call the real
 * operator GraphQL API's Field Mapping chat extraction, against the real ERP type document
 * for `typeId`-as-`erpType` — not gated by `usesGraphql` like the rest of this file, and
 * not reading or writing the fixture store above. Real extraction has nothing to extract
 * from in a fixture, and the document it writes into is BE-08's real, versioned one, kept
 * entirely apart from this page's fixture `FieldMapping` rows.
 *
 * Staying fixture-only for the rest of this file is a recorded decision, not an oversight
 * — see BE-31. Moving the *display* side onto the same real document needs its own scoped
 * plan first: the UI's fixture-era display types carry fields (health, per-connection
 * usage, formula/sampleResult) the backend's GraphQL types don't return yet; there's no
 * backend-side catalog behind `/setup/erp-types`' own list; and the backend's real
 * draft/live/retired state would have to replace this file's invented version/`in_review`
 * state machine. Revisit before the first real customer onboarding, or sooner if an
 * operator is relying on what this page shows to mean what the chat just changed.
 */
import { graphqlRequest } from "@/api/client";
import {
  APPLY_FIELD_MAPPING_CHAT_CHANGE_MUTATION,
  type ChatProposalReply,
  PROPOSE_FIELD_MAPPING_CHANGE_MUTATION,
} from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { newId } from "@/lib/ids";
import { NotFoundError, RejectedError, respond } from "../client";
import type { Id } from "../types";
import { mappingFixtures, type MappingFixture } from "./fixtures";
import type {
  ChatMessage,
  ChatReply,
  FieldMapping,
  MappingSet,
  MissingChoice,
  ProposedFieldChange,
  Transform,
} from "./types";
import { assertEditable, findVersion, type VersionRef } from "./versionGuard";

export type { VersionRef };

function request<TData>(query: string, variables: Record<string, unknown>): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

/** A rule dict in plain words, for the chat message and the proposal's before/after. */
export function describeRule(transform: string, rule: Record<string, unknown>): string {
  if (transform === "copy" && typeof rule.from === "string") return `copy from "${rule.from}"`;
  if (transform === "fixed" && "const" in rule) return `always "${String(rule.const)}"`;
  return `${transform} (${JSON.stringify(rule)})`;
}

export interface FieldMappingChange {
  fieldId: Id;
  transform: Transform;
  /** New choice per missing-value policy ID. */
  missing: Record<Id, MissingChoice>;
  /** The source field picked for a Copy/Look up/Translate mapping (FE-01). `undefined`
   * leaves the field's sources as they are - other recipes (Calculate, Rules, ...) keep
   * whatever multi-field sources they already have. */
  source?: string | null;
}

export interface MappingApi {
  mapping: (ref: VersionRef) => Promise<MappingSet>;
  /** Sends the conversation so far plus a new message to the real chat extraction (BE-13);
   * returns the assistant's reply and, when it could resolve one, a proposed change to
   * review — never applied until `applyChatChange` is called on it. */
  chat: (
    input: VersionRef & {
      history: ChatMessage[];
      message: string;
      /** The field open in the detail pane, if any, so the reply can speak to it. */
      fieldLabel: string | null;
      /** That field's real id (BE-29) — sent as the `fieldId` GraphQL variable so the
       * resolver scopes to it directly, instead of relying only on `fieldLabel`'s text
       * prefix below and the model's own inference across turns. Never a connection's own
       * override id — chat only ever edits the type-level field (see the panel's own
       * "applies to every connection" copy), so a selected override row's caller passes
       * the type-level id it replaces. No `connectionId` either, for the same reason: the
       * resolver takes one, but chat never scopes to a single connection. */
      fieldId: Id | null;
    },
  ) => Promise<ChatReply>;
  /** Accepts a chat-proposed change: saves it straight to the real ERP type document's
   * draft (the same versioned document the manual editor will eventually write to —
   * see this file's header comment for why that's not `saveFieldMapping` below). */
  applyChatChange: (input: { typeId: Id; change: ProposedFieldChange }) => Promise<void>;
  /**
   * Saves one field to the draft. "type" changes the ERP type standard; "connection" saves it
   * as the scope connection's own change. A field that is already a connection's own change
   * stays with that connection.
   */
  saveFieldMapping: (
    input: VersionRef & { scope: "type" | "connection"; change: FieldMappingChange },
  ) => Promise<MappingSet>;
}

// ---------- Fixture implementation ----------

const store = new Map<string, MappingFixture>();

function stored(ref: VersionRef): MappingFixture {
  findVersion(ref);
  const key = `${ref.typeId}@${String(ref.version)}`;
  let fx = store.get(key);
  if (!fx) {
    const base = mappingFixtures[ref.typeId];
    if (!base) throw new NotFoundError("Field mapping");
    fx = structuredClone(base);
    store.set(key, fx);
  }
  return fx;
}

/** Type mappings, each replaced by the connection's own change if it has one. */
function visible(fields: FieldMapping[]): FieldMapping[] {
  const out: FieldMapping[] = [];
  for (const fm of fields) {
    if (fm.connectionId === null) {
      out.push(fields.find((c) => c.replaces === fm.id) ?? fm);
    } else if (fm.replaces === null) {
      out.push(fm);
    }
  }
  return out;
}

function mappingSet(ref: VersionRef): MappingSet {
  const fx = stored(ref);
  return { typeId: ref.typeId, version: ref.version, ...fx, fields: visible(fx.fields) };
}

/** The sample already recorded for this source field name, anywhere in the document. */
function sourceSample(fields: FieldMapping[], name: string): string {
  for (const f of fields) {
    const found = f.sources.find((s) => s.name === name);
    if (found) return found.sample;
  }
  return "";
}

function applyChange(target: FieldMapping, change: FieldMappingChange, fields: FieldMapping[]): FieldMapping {
  const missing = target.missing.map((p) => {
    const choice = change.missing[p.id] ?? p.choice;
    if (!p.choices.includes(choice)) throw new RejectedError(`"${choice}" can't be used for: ${p.situation}`);
    return { ...p, choice };
  });
  const sources =
    change.source === undefined
      ? target.sources
      : change.source === null
        ? []
        : [{ name: change.source, sample: sourceSample(fields, change.source) }];
  return { ...target, transform: change.transform, missing, sources };
}

export const fixtureMappingApi: MappingApi = {
  mapping: async (ref) => respond(mappingSet(ref)),
  // Real extraction (BE-13) — see this file's header comment for why this one call isn't
  // a fixture, unlike everything else here.
  chat: async ({ typeId, message, fieldLabel, fieldId, history }) => {
    const data = await request<{ proposeFieldMappingChange: ChatProposalReply }>(
      PROPOSE_FIELD_MAPPING_CHANGE_MUTATION,
      {
        erpType: typeId,
        message: fieldLabel ? `Regarding "${fieldLabel}": ${message}` : message,
        fieldId: fieldId ?? null,
        history: history.map((m) => ({ role: m.role, text: m.text })),
      },
    );
    const reply = data.proposeFieldMappingChange;
    if (reply.change) {
      const c = reply.change;
      const text = `${c.target}: ${describeRule(c.oldTransform, c.oldRule)} \u2192 ${describeRule(c.newTransform, c.newRule)}. ${c.why}`;
      return {
        message: { id: newId("chat"), role: "assistant", text },
        proposal: {
          fieldId: c.fieldId,
          target: c.target,
          oldTransform: c.oldTransform as Transform,
          oldRule: c.oldRule,
          newTransform: c.newTransform as Transform,
          newRule: c.newRule,
          why: c.why,
          confidence: c.confidence,
          baseVersion: reply.baseVersion,
        },
      };
    }
    return {
      message: {
        id: newId("chat"),
        role: "assistant",
        text: reply.clarification ?? "I couldn't make sense of that — could you rephrase it?",
      },
      proposal: null,
    };
  },
  // `change.baseVersion` is the document's version `chat` captured at propose time — never
  // re-queried here, or the stale-version guard would compare the document to itself and
  // never reject a change made stale by someone else saving in between.
  applyChatChange: async ({ typeId, change }) => {
    const result = await request<{ applyFieldMappingChatChange: { saved: boolean } }>(
      APPLY_FIELD_MAPPING_CHAT_CHANGE_MUTATION,
      {
        erpType: typeId,
        fieldId: change.fieldId,
        newTransform: change.newTransform,
        newRule: change.newRule,
        baseVersion: change.baseVersion,
      },
    );
    if (!result.applyFieldMappingChatChange.saved) {
      throw new RejectedError("Couldn't save that change to the draft — it may need another look.");
    }
  },
  saveFieldMapping: async ({ scope, change, ...ref }) => {
    assertEditable(ref);
    const fx = stored(ref);
    const i = fx.fields.findIndex((x) => x.id === change.fieldId);
    const existing = fx.fields[i];
    if (!existing) throw new NotFoundError("Field mapping");
    if (existing.connectionId !== null || scope === "type") {
      fx.fields[i] = applyChange(existing, change, fx.fields);
    } else {
      if (!fx.connection) throw new RejectedError("This ERP type has no connection to save changes for.");
      const own: FieldMapping = {
        ...applyChange(existing, change, fx.fields),
        id: newId("mapping"),
        connectionId: fx.connection.id,
        replaces: existing.id,
      };
      fx.fields.push(own);
    }
    return respond(mappingSet(ref));
  },
};

export const mappingApi: MappingApi = fixtureMappingApi;
