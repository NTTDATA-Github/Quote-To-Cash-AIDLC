/*
 * Pure rules the fixture API applies the way the backend will: how checks decide a
 * connection's health, and what a fresh run of the checks returns.
 */
import type { ConnectionHealth } from "@/data/types";
import type { ConnectionCheck, ConnectionDetail, ConnectionSummary } from "./types";

/** The worst check decides. A paused or not-live connection says so first. */
export function deriveHealth(c: Pick<ConnectionDetail, "paused" | "live" | "checks">): ConnectionHealth {
  if (c.paused) return "paused";
  if (!c.live) return "not_live";
  const failed = (kind: ConnectionCheck["kind"]) =>
    c.checks.some((x) => x.kind === kind && x.outcome === "failed");
  if (failed("sign_in")) return "cant_sign_in";
  if (failed("reachable") || failed("sending") || failed("reading")) return "unreachable";
  return "working";
}

interface RunInput {
  connection: Pick<ConnectionDetail, "live" | "paused" | "checks" | "signIn" | "typeShortName">;
  secretRejected: boolean;
  now: string;
}

/** Runs every check once, now. */
export function runChecks({ connection, secretRejected, now }: RunInput): ConnectionCheck[] {
  const erp = connection.typeShortName;
  const previous = (kind: ConnectionCheck["kind"]) => connection.checks.find((c) => c.kind === kind);
  let signIn: ConnectionCheck;
  if (!connection.signIn.secret) {
    signIn = { kind: "sign_in", outcome: "not_run", at: null, note: "No secret saved yet" };
  } else if (secretRejected) {
    signIn = {
      kind: "sign_in",
      outcome: "failed",
      at: now,
      note: `${erp} refused the login just now. Replace the secret with Update sign-in.`,
    };
  } else {
    signIn = { kind: "sign_in", outcome: "passed", at: now };
  }
  const reachable: ConnectionCheck = { kind: "reachable", outcome: "passed", at: now, answerMs: 290 };
  const blocked = (kind: "sending" | "reading"): ConnectionCheck | null => {
    if (!connection.live) return { kind, outcome: "not_run", at: null, note: "Starts when it goes live" };
    if (connection.paused)
      return { kind, outcome: "not_run", at: previous(kind)?.at ?? null, note: "Paused" };
    if (signIn.outcome !== "passed") {
      return { kind, outcome: "not_run", at: previous(kind)?.at ?? null, note: "Waiting for sign-in" };
    }
    return null;
  };
  const sending = blocked("sending") ?? {
    kind: "sending",
    outcome: "passed",
    at: previous("sending")?.at ?? null,
  };
  const reading = blocked("reading") ?? { kind: "reading", outcome: "passed", at: now };
  return [signIn, reachable, sending, reading];
}

export function toSummary(c: ConnectionDetail): ConnectionSummary {
  return {
    id: c.id,
    name: c.name,
    typeId: c.typeId,
    typeName: c.typeName,
    environment: c.environment,
    live: c.live,
    health: c.health,
    subsidiaryCount: c.subsidiaries.length,
  };
}
