import { queryOptions } from "@tanstack/react-query";
import { conflictsApi } from "./api";

/** Query keys for conflicts, so mutations update exactly what they change. */
export const conflictKeys = {
  board: ["conflicts", "board"] as const,
};

export const conflictQueries = {
  board: () => queryOptions({ queryKey: conflictKeys.board, queryFn: conflictsApi.board }),
};
