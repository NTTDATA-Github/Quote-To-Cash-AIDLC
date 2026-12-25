import { keepPreviousData, queryOptions } from "@tanstack/react-query";
import { searchApi } from "./api";

export const searchKeys = {
  query: (query: string) => ["search", query] as const,
};

export const searchQueries = {
  query: (query: string) =>
    queryOptions({
      queryKey: searchKeys.query(query),
      queryFn: () => searchApi.search(query),
      enabled: query.trim().length > 0,
      placeholderData: keepPreviousData,
    }),
};
