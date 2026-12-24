/** A new client-side ID for something not saved yet. The server keeps or replaces it. */
export function newId(prefix: string): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

/** Narrows a string from a form control to one of the allowed values. */
export function oneOf<T extends string>(allowed: readonly T[], value: string): T | undefined {
  return allowed.find((a) => a === value);
}

/** A trimmed form value, or `null` if it was blank — `??` can't do this: an
 * already-trimmed `""` is not nullish, so it would pass straight through. */
export function blankToNull(value: string | undefined): string | null {
  // eslint-disable-next-line @typescript-eslint/prefer-nullish-coalescing -- that's the point: "" must become null too, not just undefined.
  return value ? value : null;
}
