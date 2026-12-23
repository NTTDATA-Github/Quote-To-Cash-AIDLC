import { describe, expect, it } from "vitest";
import { evaluateStatusRules } from "./engine";
import { statusRuleFixtures } from "./statusRules";

const sap = statusRuleFixtures["sap-s4"]!;
const v2 = sap.byVersion[2]!;
const withEu = [...sap.byConnection["sap-eu"]!.rules, ...v2];

describe("status rule evaluation (fixture stand-in for the engine)", () => {
  it("lets the connection's own rule win first", () => {
    const trial = evaluateStatusRules(withEu, { ...sap.sample, credit: "B" });
    expect(trial.outcome).toBe("NO_CHANGE");
    expect(trial.matchedRuleId).toBe("sap-eu-hold");
    expect(trial.trace.map((t) => t.outcome)).toEqual([
      "matched",
      "not_checked",
      "not_checked",
      "not_checked",
    ]);
  });

  it("confirms an accepted order with no credit block", () => {
    const trial = evaluateStatusRules(withEu, sap.sample);
    expect(trial.outcome).toBe("CONFIRMED");
    expect(trial.trace.map((t) => t.outcome)).toEqual(["no_match", "no_match", "no_match", "matched"]);
  });

  it("keeps the status when nothing matches", () => {
    const trial = evaluateStatusRules(v2, { process: "", billing: "", rejection: "", credit: "" });
    expect(trial).toMatchObject({ outcome: "NO_CHANGE", matchedRuleId: null });
  });

  it("compares values without regard to case or spaces", () => {
    expect(evaluateStatusRules(v2, { ...sap.sample, rejection: " c " }).outcome).toBe("CANCELLED");
  });
});
