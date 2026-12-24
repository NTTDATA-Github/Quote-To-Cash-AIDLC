import { describe, expect, it } from "vitest";
import type { RunResult } from "@/data/tester/types";
import { resultBadge } from "./ResponsePanel";

function result(overrides: Partial<RunResult>): RunResult {
  return {
    mode: "live",
    httpStatus: null,
    durationMs: null,
    savedAt: null,
    values: [],
    understood: [],
    raw: "",
    error: null,
    ...overrides,
  };
}

describe("resultBadge", () => {
  it("shows a bare status, not a misleading 'OK', for a non-2xx live result", () => {
    // NetSuite's `find_existing` 404 is a normal "not found" answer (`not_found_ok`),
    // not an error — it must not read as the self-contradictory "404 OK".
    const badge = resultBadge(result({ httpStatus: 404, durationMs: 110 }), false);
    expect(badge.text).toBe("404 · 110 ms");
    expect(badge.tone).toBe("success");
  });

  it("still shows 'OK' for a real 2xx live result", () => {
    const badge = resultBadge(result({ httpStatus: 200, durationMs: 50 }), false);
    expect(badge.text).toBe("200 OK · 50 ms");
  });

  it("shows a danger badge for a failed result instead of a success tone", () => {
    const badge = resultBadge(result({ error: "connection refused" }), false);
    expect(badge).toEqual({ tone: "danger", text: "Failed: connection refused" });
  });
});
