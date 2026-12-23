/** Which backend a domain's `api.ts` talks to. "fixtures" (default) serves in-memory
 * samples; "graphql" calls the real operator GraphQL API. A domain switches by checking
 * this once, at module load, in its own `api.ts` — see `data/orders/api.ts`. */
export const usesGraphql = import.meta.env.VITE_DATA_SOURCE === "graphql";
