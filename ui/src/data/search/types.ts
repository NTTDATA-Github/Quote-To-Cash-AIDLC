/*
 * The top-nav "Search or ask" box's literal search half (BE-03/FE-06). The "ask"
 * (natural-language) half is deliberately out of scope — see BE-03's resolution notes.
 */

export type SearchEntityType = "order" | "connection" | "subsidiary" | "reseller" | "conflict";

export interface SearchResult {
  entityType: SearchEntityType;
  id: string;
  title: string;
  subtitle: string;
}
