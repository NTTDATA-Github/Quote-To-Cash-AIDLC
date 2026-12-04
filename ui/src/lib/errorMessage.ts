/** Error text safe to put on screen. A thrown Error's own `.message` can be anything a
 * resolver happened to raise — network detail, a library's exception text, whatever a bug
 * produced — so showing it verbatim in production risks putting internal detail (hostnames,
 * stack-shaped text) in front of someone who isn't a developer. Same convention as
 * RouteErrorScreen: the real message is a developer's tool, shown only in DEV; everyone else
 * gets a safe, generic one. */
export function safeErrorMessage(error: unknown, fallback: string): string {
  if (import.meta.env.DEV && error instanceof Error) return error.message;
  return fallback;
}
