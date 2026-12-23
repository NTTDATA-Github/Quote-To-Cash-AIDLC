/** A new client-side ID for something not saved yet. The server keeps or replaces it. */
export function newId(prefix: string): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

/** Narrows a string from a form control to one of the allowed values. */
export function oneOf<T extends string>(allowed: readonly T[], value: string): T | undefined {
  return allowed.find((a) => a === value);
}
