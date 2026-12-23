/*
 * Shared plumbing for the data layer. Every domain module (`data/<domain>/api.ts`) builds
 * its fixture implementation with `respond`, and throws these errors like the API will.
 */

export class NotFoundError extends Error {
  constructor(what: string) {
    super(`${what} was not found.`);
    this.name = "NotFoundError";
  }
}

/** The server refused a change, for example an edit to a live version. */
export class RejectedError extends Error {
  constructor(reason: string) {
    super(reason);
    this.name = "RejectedError";
  }
}

const LATENCY_MS = import.meta.env.MODE === "test" ? 0 : 150;

/** Resolves with a deep copy after a short delay, so loading states are real and callers can't mutate fixtures. */
export function respond<T>(value: T): Promise<T> {
  const copy = structuredClone(value);
  return new Promise((resolve) => {
    setTimeout(() => {
      resolve(copy);
    }, LATENCY_MS);
  });
}
