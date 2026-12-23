/*
 * Pure edits on a status rule's condition tree. Every function returns a new tree and
 * leaves its input untouched, so React state updates stay predictable.
 */
import type { Condition, ConditionGroup, ConditionOp, StatusField, StatusRule } from "@/data/types";
import { OPERATOR } from "../wording";

type Item = Condition | ConditionGroup;

function mapGroups(group: ConditionGroup, fn: (g: ConditionGroup) => ConditionGroup): ConditionGroup {
  const items = group.items.map((item) => (item.kind === "group" ? mapGroups(item, fn) : item));
  return fn({ ...group, items });
}

export function setMatch(
  root: ConditionGroup,
  groupId: string,
  match: ConditionGroup["match"],
): ConditionGroup {
  return mapGroups(root, (g) => (g.id === groupId ? { ...g, match } : g));
}

export function addItem(root: ConditionGroup, groupId: string, item: Item): ConditionGroup {
  return mapGroups(root, (g) => (g.id === groupId ? { ...g, items: [...g.items, item] } : g));
}

export function removeItem(root: ConditionGroup, itemId: string): ConditionGroup {
  return mapGroups(root, (g) => ({ ...g, items: g.items.filter((i) => i.id !== itemId) }));
}

/** Number of conditions anywhere in the tree. */
export function countConditions(g: ConditionGroup): number {
  return g.items.reduce((n, i) => n + (i.kind === "group" ? countConditions(i) : 1), 0);
}

export function newCondition(id: string, field: string, op: ConditionOp, values: string[]): Condition {
  return { kind: "condition", id, field, op, values: OPERATOR[op].takesValues ? values : [] };
}

export function newGroup(id: string, match: ConditionGroup["match"] = "any"): ConditionGroup {
  return { kind: "group", id, match, items: [] };
}

/** Splits "B, 01 ,02" into ["B", "01", "02"]. */
export function parseValues(text: string): string[] {
  return text
    .split(",")
    .map((v) => v.trim())
    .filter((v) => v !== "");
}

/** A rule as one sentence, for the rule list: "Credit check is any of B or Delivery block is any of 01, 02". */
export function describeGroup(g: ConditionGroup, fields: StatusField[]): string {
  const label = (key: string) => fields.find((f) => f.key === key)?.label ?? key;
  const one = (item: Item): string => {
    if (item.kind === "group") {
      return `(${item.items.map(one).join(item.match === "all" ? " and " : " or ")})`;
    }
    const op = OPERATOR[item.op];
    return [label(item.field), op.label, op.takesValues ? item.values.join(", ") : ""]
      .filter(Boolean)
      .join(" ");
  };
  if (g.items.length === 0) return "No conditions yet";
  return g.items.map(one).join(g.match === "all" ? " and " : " or ");
}

export function replaceRule(rules: StatusRule[], next: StatusRule): StatusRule[] {
  return rules.map((r) => (r.id === next.id ? next : r));
}
