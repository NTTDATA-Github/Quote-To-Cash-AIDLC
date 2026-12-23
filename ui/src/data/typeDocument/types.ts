/*
 * The ERP type's JSON document, as the operator GraphQL API will return it. Every other
 * ERP type tab edits this same file.
 */
import type { ConnectionRef, Id } from "../types";

export interface DiffLine {
  kind: "same" | "removed" | "added";
  text: string;
}

/** Text with inline code and emphasis, for assistant explanations. */
export interface RichPart {
  kind: "text" | "code" | "strong";
  text: string;
}

export type CheckState = "pass" | "fail" | "waiting";

export interface DocumentCheck {
  id: "syntax" | "schema" | "examples" | "connections" | "secrets" | "approval";
  label: string;
  state: CheckState;
  /** Why it failed, in plain words. */
  detail?: string;
}

export interface MergedDocument {
  connection: ConnectionRef;
  text: string;
  /** 1-based numbers of the lines that differ from the ERP type. */
  changedLines: number[];
}

export interface DocumentView {
  typeId: Id;
  version: number;
  text: string;
  /** 1-based numbers of the lines changed since the previous version. */
  changedLines: number[];
  /** What one connection runs: the type plus its own changes. Read-only. */
  merged: MergedDocument | null;
  /** "Changed in draft v2", in plain words. */
  changes: string[];
  /** Which tab edits which part of the file. */
  tabMap: { keys: string; tab: string }[];
  /** The checks as they stand for the saved file. */
  checks: DocumentCheck[];
}

export interface DocumentProposal {
  id: Id;
  explanation: RichPart[];
  /** False when the assistant couldn't work out a change. */
  applicable: boolean;
  diff: DiffLine[];
  /** What the assistant checked, for example "Schema valid". */
  checks: string[];
  /** The whole file with the change applied, for "Edit before applying". */
  proposedText: string;
}

export interface SaveDocumentResult {
  saved: boolean;
  checks: DocumentCheck[];
  view: DocumentView;
}

export interface AppliedChange {
  changeId: Id;
  view: DocumentView;
}
