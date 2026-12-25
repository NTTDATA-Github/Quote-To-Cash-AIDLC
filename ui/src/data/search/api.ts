/*
 * The top-nav "Search or ask" box's literal search (BE-03/FE-06). One method, `search`,
 * dual-mode like every other domain: `graphqlSearchApi` calls BE-03's real `globalSearch`
 * query; `fixtureSearchApi` reuses each domain's own already-public `xApi` (never their
 * raw fixtures) and ranks the combined list with `rankMatches`, a stand-in for the
 * backend's own ranking (see `rank.ts`). The "ask" (natural-language) half is
 * deliberately out of scope — see BE-03's resolution notes.
 */
import { graphqlRequest } from "@/api/client";
import { GLOBAL_SEARCH_QUERY, type GlobalSearchResult } from "@/api/queries/admin";
import { getIdToken } from "@/auth/AuthContext";
import { connectionsApi } from "@/data/connections/api";
import { conflictsApi } from "@/data/conflicts/api";
import { ordersApi } from "@/data/orders/api";
import { resellersApi } from "@/data/resellers/api";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import { usesGraphql } from "../dataSource";
import { rankMatches, type SearchCandidate } from "./rank";
import type { SearchResult } from "./types";

export interface SearchApi {
  search: (query: string) => Promise<SearchResult[]>;
}

// ---------- Fixture implementation ----------

const fixtureSearchApi: SearchApi = {
  search: async (query) => {
    if (!query.trim()) return [];

    // Fixture-mode-only limitation: `orders({})` returns only the first page (25) of
    // orders, unlike the other domains' unfiltered lists — fine at this fixture's data
    // volume (well under the page size), but not a real search index. See BE-03/graphqlSearchApi.
    const [orderPage, connections, subsidiaries, resellers, board] = await Promise.all([
      ordersApi.orders({}),
      connectionsApi.connections(),
      subsidiariesApi.subsidiaries(),
      resellersApi.resellers(),
      conflictsApi.board(),
    ]);

    const candidates: SearchCandidate<SearchResult>[] = [
      ...orderPage.items.map((o) => ({
        item: {
          entityType: "order" as const,
          id: o.id,
          title: o.number,
          subtitle: `Order · ${o.reseller.name}`,
        },
        fields: [o.number, o.id, o.reseller.name, o.subsidiary.name],
      })),
      ...connections.map((c) => ({
        item: {
          entityType: "connection" as const,
          id: c.id,
          title: c.name,
          subtitle: `Connection · ${c.typeName}`,
        },
        fields: [c.id, c.name, c.typeName],
      })),
      ...subsidiaries.map((s) => ({
        item: {
          entityType: "subsidiary" as const,
          id: s.id,
          title: s.name,
          subtitle: "Subsidiary",
        },
        fields: [s.id, s.name],
      })),
      ...resellers.map((r) => ({
        item: {
          entityType: "reseller" as const,
          id: r.id,
          title: r.name,
          subtitle: "Reseller",
        },
        fields: [r.id, r.name],
      })),
      ...board.groups
        .filter((g) => g.state !== "resolved")
        .map((g) => ({
          item: {
            entityType: "conflict" as const,
            id: g.id,
            title: g.title,
            subtitle: `Conflict · order ${g.orders[0]?.number ?? "—"}`,
          },
          fields: [g.title, ...g.orders.map((o) => o.number), ...g.orders.map((o) => o.resellerName)],
        })),
    ];

    return rankMatches(query, candidates);
  },
};

// ---------- GraphQL implementation ----------

const graphqlSearchApi: SearchApi = {
  search: async (query) => {
    if (!query.trim()) return [];
    const { globalSearch } = await graphqlRequest<{ globalSearch: GlobalSearchResult[] }>(
      "operator",
      GLOBAL_SEARCH_QUERY,
      { query },
      getIdToken(),
    );
    return globalSearch;
  },
};

export const searchApi: SearchApi = usesGraphql ? graphqlSearchApi : fixtureSearchApi;
