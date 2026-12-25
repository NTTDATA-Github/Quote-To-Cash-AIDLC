import { describe, expect, it } from "vitest";
import { rankMatches, type SearchCandidate } from "./rank";

function candidate(item: string, ...fields: string[]): SearchCandidate<string> {
  return { item, fields };
}

describe("rankMatches", () => {
  it("matches nothing for a blank query", () => {
    const candidates = [candidate("ord-1", "ord-1")];
    expect(rankMatches("", candidates)).toEqual([]);
    expect(rankMatches("   ", candidates)).toEqual([]);
  });

  it("ranks an exact match above a substring match", () => {
    const exact = candidate("ord-104", "ord-104");
    const substring = candidate("ord-1040", "ord-1040");
    expect(rankMatches("ord-104", [substring, exact])).toEqual(["ord-104", "ord-1040"]);
  });

  it("ranks a prefix match above a plain substring match", () => {
    const prefix = candidate("r1", "Acme Corp");
    const middle = candidate("r2", "The Acme Partnership");
    expect(rankMatches("acme", [middle, prefix])).toEqual(["r1", "r2"]);
  });

  it("matches on any field, not just the first", () => {
    const c = candidate("sub-1", "sub-1", "Northwind Traders");
    expect(rankMatches("northwind", [c])).toEqual(["sub-1"]);
  });

  it("is case-insensitive", () => {
    const c = candidate("conn-1", "SAP US");
    expect(rankMatches("sap us", [c])).toEqual(["conn-1"]);
  });

  it("matches an unrelated query to nothing", () => {
    const c = candidate("ord-1", "ord-1", "Acme Corp");
    expect(rankMatches("zzz-completely-unrelated", [c])).toEqual([]);
  });

  it("respects the limit", () => {
    const candidates = Array.from({ length: 5 }, (_, i) => candidate(`ord-${String(i)}`, "ord-x"));
    expect(rankMatches("ord-x", candidates, 3)).toHaveLength(3);
  });

  it("keeps candidates' own order for ties", () => {
    const a = candidate("ord-a", "widget");
    const b = candidate("ord-b", "widget");
    expect(rankMatches("widget", [a, b])).toEqual(["ord-a", "ord-b"]);
    expect(rankMatches("widget", [b, a])).toEqual(["ord-b", "ord-a"]);
  });
});
