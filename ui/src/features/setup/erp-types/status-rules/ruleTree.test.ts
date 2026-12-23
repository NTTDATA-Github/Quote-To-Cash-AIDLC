import { describe, expect, it } from "vitest";
import type { ConditionGroup, StatusField } from "@/data/types";
import {
  addItem,
  countConditions,
  describeGroup,
  newCondition,
  newGroup,
  parseValues,
  removeItem,
  setMatch,
} from "./ruleTree";

const fields: StatusField[] = [
  { key: "process", erpField: "OverallSDProcessStatus", label: "Process status" },
  { key: "credit", erpField: "TotalCreditCheckStatus", label: "Credit check" },
];

const tree: ConditionGroup = {
  kind: "group",
  id: "root",
  match: "all",
  items: [
    newCondition("c1", "process", "any_of", ["A", "B"]),
    {
      kind: "group",
      id: "g1",
      match: "any",
      items: [
        newCondition("c2", "credit", "empty", ["ignored"]),
        newCondition("c3", "credit", "any_of", ["A"]),
      ],
    },
  ],
};

describe("rule tree edits", () => {
  it("changes how a nested group matches without touching the original", () => {
    const next = setMatch(tree, "g1", "all");
    expect(next.items[1]).toMatchObject({ id: "g1", match: "all" });
    expect(tree.items[1]).toMatchObject({ id: "g1", match: "any" });
  });

  it("adds to and removes from nested groups", () => {
    const added = addItem(tree, "g1", newCondition("c4", "process", "none_of", ["C"]));
    expect(countConditions(added)).toBe(4);
    const removed = removeItem(added, "c2");
    expect(countConditions(removed)).toBe(3);
    expect(countConditions(removeItem(tree, "g1"))).toBe(1);
  });

  it("adds an empty group to the root", () => {
    const next = addItem(tree, "root", newGroup("g2"));
    expect(next.items).toHaveLength(3);
    expect(next.items[2]).toEqual({ kind: "group", id: "g2", match: "any", items: [] });
  });

  it("drops values for operators that take none", () => {
    expect(newCondition("c", "credit", "empty", ["x"]).values).toEqual([]);
  });

  it("describes a rule as a sentence", () => {
    expect(describeGroup(tree, fields)).toBe(
      "Process status is any of A, B and (Credit check is empty or Credit check is any of A)",
    );
    expect(describeGroup(newGroup("e"), fields)).toBe("No conditions yet");
  });

  it("parses comma-separated values", () => {
    expect(parseValues(" B, 01 ,,02 ")).toEqual(["B", "01", "02"]);
  });
});
