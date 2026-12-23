import { useQueryClient } from "@tanstack/react-query";
import { keys } from "@/data/resellers/queries";
import type { ResellerDetail } from "@/data/resellers/types";

/** Puts a saved reseller in the cache and refreshes the list, whose badges may have changed. */
export function useSaveReseller() {
  const queryClient = useQueryClient();
  return (saved: ResellerDetail) => {
    queryClient.setQueryData(keys.detail(saved.id), saved);
    void queryClient.invalidateQueries({ queryKey: keys.list });
  };
}
