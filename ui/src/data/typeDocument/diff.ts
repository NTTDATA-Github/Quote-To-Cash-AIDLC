/*
 * Line diff used by the fixture implementation, standing in for the backend's version
 * compare. Deleted when `compareTypeDocument` moves to GraphQL.
 */
import type { DiffLine } from "./types";

export function splitLines(text: string): string[] {
  return text.split(/\r?\n/);
}

/** Longest-common-subsequence line diff: removed lines come before the added lines that replace them. */
export function diffLines(before: string[], after: string[]): DiffLine[] {
  const n = before.length;
  const m = after.length;
  // lcs[i][j] = length of the LCS of before[i..] and after[j..]
  const lcs: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  const at = (i: number, j: number) => lcs[i]?.[j] ?? 0;
  for (let i = n - 1; i >= 0; i--) {
    const row = lcs[i];
    if (!row) continue;
    for (let j = m - 1; j >= 0; j--) {
      row[j] = before[i] === after[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n || j < m) {
    const a = before[i];
    const b = after[j];
    if (a !== undefined && b !== undefined && a === b) {
      out.push({ kind: "same", text: a });
      i++;
      j++;
    } else if (b !== undefined && (a === undefined || at(i, j + 1) > at(i + 1, j))) {
      out.push({ kind: "added", text: b });
      j++;
    } else if (a !== undefined) {
      out.push({ kind: "removed", text: a });
      i++;
    }
  }
  return out;
}

/** 1-based numbers of the lines in `after` that are new or changed compared with `before`. */
export function changedLineNumbers(before: string, after: string): number[] {
  const numbers: number[] = [];
  let line = 0;
  for (const d of diffLines(splitLines(before), splitLines(after))) {
    if (d.kind === "removed") continue;
    line++;
    if (d.kind === "added") numbers.push(line);
  }
  return numbers;
}
