/*
 * Field mapping types, as the operator GraphQL API will return them.
 * A mapping says how one field is filled: from which source fields, and how.
 */
import type { Id } from "../types";

/** "send": what we put into the ERP. "read": what we read back from it. */
export type MappingDirection = "send" | "read";

export const TRANSFORMS = [
  "copy",
  "lookup",
  "translate",
  "calculate",
  "condition",
  "fixed",
  "rules",
  "format",
  "unset",
] as const;
export type Transform = (typeof TRANSFORMS)[number];

/** One piece of the sentence that describes a mapping. */
export interface FormulaPart {
  kind: "word" | "field" | "value";
  text: string;
}

export const MISSING_CHOICES = ["leave_empty", "hold", "use_connection_setting"] as const;
export type MissingChoice = (typeof MISSING_CHOICES)[number];

/** What happens when a source value is missing or unexpected. */
export interface MissingPolicy {
  id: Id;
  /** The situation, for example "RequestedQuantity is 0". */
  situation: string;
  choice: MissingChoice;
  /** The choices that make sense here. */
  choices: MissingChoice[];
}

export interface SourceField {
  name: string;
  sample: string;
}

/** A calculation the engine can try with typed values. */
export type LiveTest =
  | {
      kind: "divide_round";
      numerator: string;
      denominator: string;
      decimals: number;
      /** Appended to the result, for example the currency. */
      suffix: string;
    }
  | { kind: "last_chars"; field: string; count: number };

export interface SavedExample {
  id: Id;
  /** The example's inputs in plain words, for example "NetAmount 100.00, qty 3". */
  label: string;
  inputs: Record<string, string>;
  expected: string;
}

export interface FieldMapping {
  id: Id;
  direction: MappingDirection;
  /** Short names of the sources, shown in the list. */
  from: string[];
  /** The field being filled. */
  target: string;
  technicalName: string;
  transform: Transform;
  /** Set when this mapping is one connection's own change. */
  connectionId: Id | null;
  /** For a connection's own change: the type mapping it replaces, if any. */
  replaces: Id | null;
  sources: SourceField[];
  formula: FormulaPart[];
  /** The same mapping as an expression, as in the JSON file. */
  code: string;
  /** What the sample order gives. */
  sampleResult: string;
  missing: MissingPolicy[];
  test: LiveTest | null;
  examples: SavedExample[];
}

export interface ChatMessage {
  id: Id;
  role: "user" | "assistant";
  text: string;
}

/** A structured, reviewable change the chat assistant proposes for one field (BE-13) —
 * never applied on its own; the panel shows it and waits for an explicit accept. */
export interface ProposedFieldChange {
  fieldId: Id;
  target: string;
  oldTransform: Transform;
  /** As the engine's rule grammar, e.g. {"from": "list_price"} or {"const": "0"}. */
  oldRule: Record<string, unknown>;
  newTransform: Transform;
  newRule: Record<string, unknown>;
  why: string;
  /** 0-100. */
  confidence: number;
  /** The document's version this proposal was made against — carried straight through to
   * `applyChatChange`, never re-queried (see that function's own comment for why). */
  baseVersion: number;
}

/** What the assistant sent back for one message: a change to review, or (when it
 * couldn't confidently produce one) a clarifying question — never both. */
export interface ChatReply {
  message: ChatMessage;
  proposal: ProposedFieldChange | null;
}

export interface ScopeConnection {
  id: Id;
  name: string;
  /** Tag on its own changes, for example "SAP, EU only". */
  tag: string;
  /** The same, in sentences, for example "EU only". */
  shortTag: string;
}

export interface MappingSet {
  typeId: Id;
  version: number;
  /** The connection whose own changes are shown next to the type's mappings. */
  connection: ScopeConnection | null;
  /** How many fields the ERP has in each direction. */
  totalFields: Record<MappingDirection, number>;
  sampleOrder: string;
  fields: FieldMapping[];
}

export interface ExampleRun {
  exampleId: Id;
  actual: string | null;
  passed: boolean;
}
