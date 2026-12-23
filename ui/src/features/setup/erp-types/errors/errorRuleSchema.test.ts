import { describe, expect, it } from "vitest";
import type { ErrorRule } from "@/data/types";
import { errorRuleSchema, formatStatuses, parseStatuses, toFormValues, toRuleInput } from "./errorRuleSchema";

describe("status codes", () => {
  it("reads codes and the word timeout, without duplicates", () => {
    expect(parseStatuses("429, 503 ,Timeout, 503")).toEqual([429, 503, "TIMEOUT"]);
  });

  it.each(["", "abc", "42", "600", "400;401"])("rejects %j", (text) => {
    expect(parseStatuses(text)).toBeNull();
  });

  it("round-trips through the text form", () => {
    expect(parseStatuses(formatStatuses([400, "TIMEOUT"]))).toEqual([400, "TIMEOUT"]);
  });
});

describe("error rule form", () => {
  const existing: ErrorRule = {
    id: "r1",
    match: { statuses: [400], otherwise: true },
    action: "needs_decision",
    resellerMessage: "Your supplier could not accept this order.",
    builtIn: false,
  };

  it("rejects bad status codes with a message", () => {
    const result = errorRuleSchema.safeParse({ ...toFormValues(), statuses: "4xx" });
    expect(result.success).toBe(false);
  });

  it("keeps match parts the form doesn't edit", () => {
    const input = toRuleInput({ ...toFormValues(existing), statuses: "400, 422" }, existing);
    expect(input.match).toEqual({ statuses: [400, 422], otherwise: true });
  });

  it("tells resellers nothing when the message is empty", () => {
    const input = toRuleInput({ ...toFormValues(existing), resellerMessage: "" }, existing);
    expect(input).toMatchObject({ resellerMessage: null, silentNote: "Nothing" });
  });
});
