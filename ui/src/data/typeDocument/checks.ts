/*
 * Stand-in for the backend's checks on an ERP type document, so "Check and save to draft"
 * works before the API exists. The backend is the source of truth; this file is deleted
 * when `saveTypeDocument` moves to GraphQL.
 */
import type { DocumentCheck } from "./types";

export const ALLOWED_TOP_LEVEL_KEYS = [
  "erp_type",
  "version",
  "api_style",
  "auth",
  "operations",
  "status_rules",
  "errors",
] as const;

/** Key names that hold secrets. Their values must be vault references, never literals. */
const SECRET_KEY = /password|passwd|secret|token|api[_-]?key|private[_-]?key|credential/i;
const VAULT_REFERENCE = "secret://";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export type ParsedDocument = { ok: true; doc: unknown } | { ok: false; detail: string };

/** Parses the text as JSON, with the parser's message when it isn't valid. */
export function parseDocument(text: string): ParsedDocument {
  try {
    return { ok: true, doc: JSON.parse(text) };
  } catch (e) {
    return { ok: false, detail: e instanceof Error ? e.message : "The file isn't valid JSON." };
  }
}

/** Paths like `operations.submit.password` of keys that look like secrets and carry a literal value. */
export function findSecrets(value: unknown, path = ""): string[] {
  if (Array.isArray(value)) return value.flatMap((item, i) => findSecrets(item, `${path}[${i}]`));
  if (!isRecord(value)) return [];
  return Object.entries(value).flatMap(([key, inner]) => {
    const here = path ? `${path}.${key}` : key;
    const literal =
      (typeof inner === "string" && inner.trim() !== "" && !inner.startsWith(VAULT_REFERENCE)) ||
      typeof inner === "number";
    return SECRET_KEY.test(key) && literal ? [here] : findSecrets(inner, here);
  });
}

/** Problems with the document's shape. An empty list means it matches the schema. */
export function schemaProblems(doc: unknown, version: number): string[] {
  if (!isRecord(doc)) return ["The file must be one JSON object."];
  const problems: string[] = [];
  const allowed: readonly string[] = ALLOWED_TOP_LEVEL_KEYS;
  for (const key of Object.keys(doc)) {
    if (!allowed.includes(key)) problems.push(`Unknown key "${key}".`);
  }
  if (typeof doc.erp_type !== "string" || doc.erp_type === "") problems.push(`"erp_type" must be text.`);
  if (doc.version !== version) problems.push(`"version" must be ${version}.`);
  if (!isRecord(doc.operations)) problems.push(`"operations" must be an object.`);
  if ("status_rules" in doc && !Array.isArray(doc.status_rules)) {
    problems.push(`"status_rules" must be a list.`);
  }
  return problems;
}

/** A connection that uses this ERP type, and the sign-in method it uses. */
export interface ConnectionSignIn {
  name: string;
  method: string;
}

/** Every connection's sign-in method must still be allowed, or that connection breaks. */
export function connectionProblems(doc: unknown, connections: ConnectionSignIn[]): string[] {
  if (!isRecord(doc) || !isRecord(doc.auth)) return [];
  const allowedMethods = doc.auth.allowed_methods;
  if (!Array.isArray(allowedMethods)) return [`"auth.allowed_methods" must be a list.`];
  const problems = connections
    .filter((c) => !allowedMethods.includes(c.method))
    .map((c) => `${c.name} signs in with ${c.method}, which is no longer allowed.`);
  const def = doc.auth.default;
  if (def !== undefined && !allowedMethods.includes(def)) {
    problems.push(`The sign-in default ${JSON.stringify(def)} isn't one of the allowed methods.`);
  }
  return problems;
}

export interface CheckContext {
  version: number;
  /** Saved examples of this version. */
  exampleCount: number;
  /** For example "Both SAP connections". */
  connectionsLabel: string;
  connections: ConnectionSignIn[];
  /** True for a draft waiting for someone else's approval. */
  needsApproval: boolean;
}

function check(id: DocumentCheck["id"], label: string, problems: string[], skipped = false): DocumentCheck {
  if (skipped) return { id, label, state: "fail", detail: "Not checked until the file matches the schema." };
  return problems.length === 0
    ? { id, label, state: "pass" }
    : { id, label, state: "fail", detail: problems.join(" ") };
}

/** Runs every check on a parsed document. */
export function checkDocument(doc: unknown, ctx: CheckContext): DocumentCheck[] {
  const schema = schemaProblems(doc, ctx.version);
  const invalid = schema.length > 0;
  const secrets = findSecrets(doc).map((p) => `"${p}" has a value. Keep secrets in the connection's vault.`);
  const checks: DocumentCheck[] = [
    check("schema", "Matches the schema; unknown keys are rejected", schema),
    check(
      "examples",
      ctx.exampleCount > 0
        ? `${ctx.exampleCount} of ${ctx.exampleCount} saved examples pass`
        : "No saved examples to run yet",
      [],
      invalid,
    ),
    check(
      "connections",
      `${ctx.connectionsLabel} still valid`,
      connectionProblems(doc, ctx.connections),
      invalid,
    ),
    check("secrets", "No passwords or secrets in the file", secrets),
  ];
  if (ctx.needsApproval) {
    checks.push({ id: "approval", label: "Waiting for approval by someone else", state: "waiting" });
  }
  return checks;
}

/** Parses and checks a document's text. A syntax error stops the other checks. */
export function checkDocumentText(text: string, ctx: CheckContext): DocumentCheck[] {
  const parsed = parseDocument(text);
  if (!parsed.ok) {
    return [{ id: "syntax", label: "The file is valid JSON", state: "fail", detail: parsed.detail }];
  }
  return checkDocument(parsed.doc, ctx);
}

export function allPass(checks: DocumentCheck[]): boolean {
  return checks.every((c) => c.state !== "fail");
}
