/*
 * ERP type document operations. Each becomes one operator GraphQL operation when its
 * backend lands; until then `fixtureTypeDocumentApi` serves fictional samples from an
 * in-memory store, and a stand-in assistant knows a few canned changes.
 *
 * Staying fixture-only is a recorded decision, not an oversight — see BE-31 (this file has
 * no real-GraphQL exception at all, unlike `mapping/api.ts`'s chat carve-out). Moving onto
 * the real `typeDocument`/`saveTypeDocumentDraft`/`approveRequest` operations needs its own
 * scoped plan: a display-type reconciliation with the backend's `DocumentViewType`, a
 * decision on whether `/setup/erp-types`' catalog list gets a backend-side equivalent, and
 * replacing this file's own draft/version state machine with the backend's real one.
 * Revisit before the first real customer onboarding, or sooner if an operator edits this
 * raw-document view expecting it to be the same document the chat panel changes.
 */
import { newId } from "@/lib/ids";
import { NotFoundError, RejectedError, respond } from "../client";
import { assertEditable, findVersion, typeDetail, type VersionRef } from "../mapping/versionGuard";
import type { Id } from "../types";
import { allPass, checkDocumentText, type CheckContext } from "./checks";
import { changedLineNumbers, diffLines, splitLines } from "./diff";
import { typeDocumentFixtures, type TypeDocumentFixture } from "./fixtures";
import type { AppliedChange, DiffLine, DocumentProposal, DocumentView, SaveDocumentResult } from "./types";

export type { VersionRef };

/** Longest file the editor accepts, in characters. */
export const MAX_DOCUMENT_LENGTH = 200_000;

export interface TypeDocumentApi {
  typeDocument: (ref: VersionRef) => Promise<DocumentView>;
  /** Line diff from `withVersion` to `ref.version`. */
  compareTypeDocument: (input: VersionRef & { withVersion: number }) => Promise<DiffLine[]>;
  /** The assistant proposes a change. Nothing is saved. */
  proposeDocumentChange: (input: VersionRef & { request: string }) => Promise<DocumentProposal>;
  applyDocumentChange: (input: VersionRef & { proposalId: Id }) => Promise<AppliedChange>;
  /** Takes back the latest applied change. */
  undoDocumentChange: (input: VersionRef & { changeId: Id }) => Promise<DocumentView>;
  /** Checks the text and saves it to the draft only if every check passes. */
  saveTypeDocument: (input: VersionRef & { text: string }) => Promise<SaveDocumentResult>;
}

// ---------- Fixture implementation ----------

interface PendingProposal {
  ref: VersionRef;
  before: string;
  after: string;
  summary: string;
}

interface AppliedEntry {
  changeId: Id;
  before: string;
  summary: string;
}

const store = structuredClone(typeDocumentFixtures);
const proposals = new Map<Id, PendingProposal>();
const history = new Map<string, AppliedEntry[]>();

const keyOf = (ref: VersionRef) => `${ref.typeId}@${String(ref.version)}`;

function fixtureFor(typeId: Id): TypeDocumentFixture {
  const fx = store[typeId];
  if (!fx) throw new NotFoundError("ERP type document");
  return fx;
}

function textOf(ref: VersionRef): string {
  findVersion(ref);
  const text = fixtureFor(ref.typeId).versions[ref.version];
  if (text === undefined) throw new NotFoundError(`The file of v${ref.version}`);
  return text;
}

function connectionsLabel(count: number, shortName: string): string {
  if (count === 0) return "No connections";
  if (count === 1) return `The ${shortName} connection`;
  if (count === 2) return `Both ${shortName} connections`;
  return `All ${count} ${shortName} connections`;
}

function checkContext(ref: VersionRef): CheckContext {
  const type = typeDetail(ref.typeId);
  const version = findVersion(ref);
  return {
    version: ref.version,
    exampleCount: version.tests?.total ?? 0,
    connectionsLabel: connectionsLabel(type.connections.length, type.shortName),
    connections: fixtureFor(ref.typeId).signIns,
    needsApproval: version.state === "in_review",
  };
}

/** The version this one was made from: the highest lower version. */
function previousVersion(ref: VersionRef): number | undefined {
  const lower = Object.keys(fixtureFor(ref.typeId).versions)
    .map(Number)
    .filter((v) => v < ref.version);
  return lower.length > 0 ? Math.max(...lower) : undefined;
}

function view(ref: VersionRef): DocumentView {
  const fx = fixtureFor(ref.typeId);
  const text = textOf(ref);
  const prev = previousVersion(ref);
  const merged = fx.merged[ref.version];
  return {
    typeId: ref.typeId,
    version: ref.version,
    text,
    changedLines: prev === undefined ? [] : changedLineNumbers(textOf({ ...ref, version: prev }), text),
    merged: merged ?? null,
    changes: fx.changes[ref.version] ?? [],
    tabMap: [
      { keys: "operations", tab: "Field mapping" },
      { keys: "status_rules", tab: "Status rules" },
      { keys: "errors", tab: "Errors and retries" },
      { keys: "auth, instance_settings", tab: "ERP connections" },
    ],
    checks: checkDocumentText(text, checkContext(ref)),
  };
}

function setText(ref: VersionRef, text: string) {
  fixtureFor(ref.typeId).versions[ref.version] = text;
}

const NOT_UNDERSTOOD: DocumentProposal["explanation"] = [
  {
    kind: "text",
    text: "I couldn't work out a change from that. Name the field and say where its value should come from.",
  },
];

function propose(ref: VersionRef, request: string): DocumentProposal {
  const before = textOf(ref);
  const canned = fixtureFor(ref.typeId).proposals.find((p) => p.matches.test(request));
  const lines = splitLines(before);
  const at = canned ? lines.indexOf(canned.find) : -1;
  if (!canned || at === -1) {
    return {
      id: newId("proposal"),
      explanation: canned
        ? [{ kind: "text", text: "That change is already in the file. There is nothing to propose." }]
        : NOT_UNDERSTOOD,
      applicable: false,
      diff: [],
      checks: [],
      proposedText: before,
    };
  }
  const after = [...lines.slice(0, at), canned.replace, ...lines.slice(at + 1)].join("\n");
  const checks = checkDocumentText(after, checkContext(ref));
  const id = newId("proposal");
  proposals.set(id, { ref, before, after, summary: canned.summary });
  const schema = checks.find((c) => c.id === "schema");
  const examples = checks.find((c) => c.id === "examples");
  return {
    id,
    explanation: canned.explanation,
    applicable: allPass(checks),
    diff: diffLines(lines, splitLines(after)).filter((d) => d.kind !== "same"),
    checks: [
      ...(schema?.state === "pass" ? ["Schema valid"] : []),
      ...(examples?.state === "pass" ? [examples.label] : []),
      ...canned.extraChecks,
    ],
    proposedText: after,
  };
}

export const fixtureTypeDocumentApi: TypeDocumentApi = {
  typeDocument: async (ref) => respond(view(ref)),
  compareTypeDocument: async ({ withVersion, ...ref }) =>
    respond(diffLines(splitLines(textOf({ ...ref, version: withVersion })), splitLines(textOf(ref)))),
  proposeDocumentChange: async ({ request, ...ref }) => {
    assertEditable(ref);
    return respond(propose(ref, request));
  },
  applyDocumentChange: async ({ proposalId, ...ref }) => {
    assertEditable(ref);
    const p = proposals.get(proposalId);
    if (!p || keyOf(p.ref) !== keyOf(ref)) throw new NotFoundError("Proposal");
    if (textOf(ref) !== p.before) {
      throw new RejectedError("The file changed since this was proposed. Ask the assistant again.");
    }
    const changeId = newId("change");
    setText(ref, p.after);
    const fx = fixtureFor(ref.typeId);
    fx.changes[ref.version] = [...(fx.changes[ref.version] ?? []), p.summary];
    history.set(keyOf(ref), [
      ...(history.get(keyOf(ref)) ?? []),
      { changeId, before: p.before, summary: p.summary },
    ]);
    proposals.delete(proposalId);
    return respond({ changeId, view: view(ref) });
  },
  undoDocumentChange: async ({ changeId, ...ref }) => {
    assertEditable(ref);
    const entries = history.get(keyOf(ref)) ?? [];
    const last = entries.at(-1);
    if (last?.changeId !== changeId) {
      throw new RejectedError("Only the latest applied change can be undone.");
    }
    setText(ref, last.before);
    const fx = fixtureFor(ref.typeId);
    const changes = fx.changes[ref.version] ?? [];
    const i = changes.lastIndexOf(last.summary);
    fx.changes[ref.version] = changes.filter((_, j) => j !== i);
    history.set(keyOf(ref), entries.slice(0, -1));
    return respond(view(ref));
  },
  saveTypeDocument: async ({ text, ...ref }) => {
    assertEditable(ref);
    if (text.length > MAX_DOCUMENT_LENGTH) {
      throw new RejectedError(`The file is longer than ${MAX_DOCUMENT_LENGTH} characters.`);
    }
    const checks = checkDocumentText(text, checkContext(ref));
    const saved = allPass(checks);
    if (saved) {
      setText(ref, text);
      // A hand edit replaces what the assistant applied, so there is nothing left to undo.
      history.delete(keyOf(ref));
    }
    return respond<SaveDocumentResult>({ saved, checks, view: view(ref) });
  },
};

export const typeDocumentApi: TypeDocumentApi = fixtureTypeDocumentApi;
