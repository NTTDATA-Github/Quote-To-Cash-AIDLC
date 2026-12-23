/*
 * Field mapping operations. Each becomes one operator GraphQL operation when its backend
 * lands; until then `fixtureMappingApi` serves fictional samples from an in-memory store.
 */
import { newId } from "@/lib/ids";
import { NotFoundError, RejectedError, respond } from "../client";
import type { Id } from "../types";
import { mappingFixtures, type MappingFixture } from "./fixtures";
import type { ChatMessage, FieldMapping, MappingSet, MissingChoice, Transform } from "./types";
import { assertEditable, findVersion, type VersionRef } from "./versionGuard";

export type { VersionRef };

export interface FieldMappingChange {
  fieldId: Id;
  transform: Transform;
  /** New choice per missing-value policy ID. */
  missing: Record<Id, MissingChoice>;
}

export interface MappingApi {
  mapping: (ref: VersionRef) => Promise<MappingSet>;
  /** Sends the conversation so far plus a new message; returns the assistant's reply. */
  chat: (
    input: VersionRef & {
      history: ChatMessage[];
      message: string;
      /** The field open in the detail pane, if any, so the reply can speak to it. */
      fieldLabel: string | null;
    },
  ) => Promise<ChatMessage>;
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

function applyChange(target: FieldMapping, change: FieldMappingChange): FieldMapping {
  const missing = target.missing.map((p) => {
    const choice = change.missing[p.id] ?? p.choice;
    if (!p.choices.includes(choice)) throw new RejectedError(`"${choice}" can't be used for: ${p.situation}`);
    return { ...p, choice };
  });
  return { ...target, transform: change.transform, missing };
}

export const fixtureMappingApi: MappingApi = {
  mapping: async (ref) => respond(mappingSet(ref)),
  chat: async ({ message, fieldLabel }) =>
    respond<ChatMessage>({
      id: newId("chat"),
      role: "assistant",
      text: `Drafted from: "${fieldLabel ? `${fieldLabel}: ${message}` : message}". Review the change on the JSON (advanced) tab before it goes into the draft.`,
    }),
  saveFieldMapping: async ({ scope, change, ...ref }) => {
    assertEditable(ref);
    const fx = stored(ref);
    const i = fx.fields.findIndex((x) => x.id === change.fieldId);
    const existing = fx.fields[i];
    if (!existing) throw new NotFoundError("Field mapping");
    if (existing.connectionId !== null || scope === "type") {
      fx.fields[i] = applyChange(existing, change);
    } else {
      if (!fx.connection) throw new RejectedError("This ERP type has no connection to save changes for.");
      const own: FieldMapping = {
        ...applyChange(existing, change),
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
