/*
 * Stand-in for the backend configuration engine's status-rule evaluation, so "Try values"
 * works before the API exists. The backend engine is the source of truth; this file is
 * deleted when `tryStatusRules` moves to GraphQL.
 */
import type { Condition, ConditionGroup, StatusRule, StatusTrial } from "../types";

function normalise(value: string | undefined): string {
  return (value ?? "").trim().toUpperCase();
}

function testCondition(c: Condition, values: Record<string, string>): boolean {
  const actual = normalise(values[c.field]);
  const expected = c.values.map(normalise);
  switch (c.op) {
    case "any_of":
      return expected.includes(actual);
    case "none_of":
      return !expected.includes(actual);
    case "empty":
      return actual === "";
    case "not_empty":
      return actual !== "";
    case "contains":
      return expected.some((e) => actual.includes(e));
    case "gt":
    case "lt": {
      const a = Number(actual);
      const b = Number(expected[0]);
      if (Number.isNaN(a) || Number.isNaN(b)) return false;
      return c.op === "gt" ? a > b : a < b;
    }
  }
}

export function testGroup(g: ConditionGroup, values: Record<string, string>): boolean {
  // An empty group never matches, so a half-written rule can't swallow every order.
  if (g.items.length === 0) return false;
  const test = (item: Condition | ConditionGroup) =>
    item.kind === "group" ? testGroup(item, values) : testCondition(item, values);
  return g.match === "all" ? g.items.every(test) : g.items.some(test);
}

/** First match wins. If nothing matches, the status is left as it is. */
export function evaluateStatusRules(rules: StatusRule[], values: Record<string, string>): StatusTrial {
  let winner: StatusRule | null = null;
  const trace: StatusTrial["trace"] = [];
  for (const rule of rules) {
    if (winner) {
      trace.push({ ruleId: rule.id, outcome: "not_checked" });
      continue;
    }
    const hit = testGroup(rule.when, values);
    if (hit) winner = rule;
    trace.push({ ruleId: rule.id, outcome: hit ? "matched" : "no_match" });
  }
  return { outcome: winner?.then ?? "NO_CHANGE", matchedRuleId: winner?.id ?? null, trace };
}
