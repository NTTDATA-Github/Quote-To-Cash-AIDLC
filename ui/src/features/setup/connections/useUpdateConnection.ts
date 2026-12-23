import { useMutation, useQueryClient } from "@tanstack/react-query";
import { connectionKeys } from "@/data/connections/queries";
import type { ConnectionDetail } from "@/data/connections/types";

/**
 * A mutation that answers with the changed connection: it replaces the cached detail and
 * refreshes the list, whose health badges may have changed.
 */
export function useUpdateConnection<V>(
  mutationFn: (variables: V) => Promise<ConnectionDetail>,
  options: { gcTime?: number } = {},
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    ...options,
    onSuccess: (detail) => {
      queryClient.setQueryData(connectionKeys.detail(detail.id), detail);
      void queryClient.invalidateQueries({ queryKey: connectionKeys.list });
    },
  });
}
