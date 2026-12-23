/*
 * Stand-in for the backend mapping engine, so "Test it" and saved examples work before the
 * API exists. The backend engine is the source of truth; this file is deleted once the
 * real engine is reachable from the UI (over GraphQL or otherwise).
 */
import type { ExampleRun, LiveTest, SavedExample } from "./types";

function toNumber(raw: string | undefined): number | null {
  const text = (raw ?? "").trim();
  if (text === "") return null;
  const n = Number(text);
  return Number.isFinite(n) ? n : null;
}

/** The result of a live test for the given inputs, or null when the field is left empty. */
export function evaluateTest(test: LiveTest, inputs: Record<string, string>): string | null {
  switch (test.kind) {
    case "divide_round": {
      const top = toNumber(inputs[test.numerator]);
      const bottom = toNumber(inputs[test.denominator]);
      if (top === null || bottom === null || bottom === 0) return null;
      const factor = 10 ** test.decimals;
      const rounded = Math.round((top / bottom) * factor) / factor;
      return `${rounded.toFixed(test.decimals)} ${test.suffix}`.trim();
    }
    case "last_chars": {
      const value = inputs[test.field] ?? "";
      return value.length > test.count ? value.slice(-test.count) : value;
    }
  }
}

/** The inputs a live test reads, in display order. */
export function testInputNames(test: LiveTest): string[] {
  return test.kind === "divide_round" ? [test.numerator, test.denominator] : [test.field];
}

export function runExamples(test: LiveTest, examples: SavedExample[]): ExampleRun[] {
  return examples.map((ex) => {
    const actual = evaluateTest(test, ex.inputs);
    return { exampleId: ex.id, actual, passed: actual === ex.expected };
  });
}
