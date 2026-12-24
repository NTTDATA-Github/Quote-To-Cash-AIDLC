/*
 * BE-01's approve/reject primitive — always the real operator GraphQL API, never a
 * fixture (unlike most of `data/`): there is nothing to meaningfully mock about "is
 * there really a pending request for this subject, and did approving it really change
 * anything" — the whole point is the server-enforced decision.
 */
import {
  APPROVE_REQUEST_MUTATION,
  type ApprovalRequest,
  PENDING_APPROVALS_QUERY,
  REJECT_REQUEST_MUTATION,
  REQUEST_SUBSIDIARY_MOVE_MUTATION,
} from "@/api/queries/admin";
import { graphqlRequest } from "@/api/client";
import { getIdToken } from "@/auth/AuthContext";

export type { ApprovalRequest };

function request<TData>(query: string, variables: Record<string, unknown>): Promise<TData> {
  return graphqlRequest<TData>("operator", query, variables, getIdToken());
}

export const approvalsApi = {
  /** Every PENDING request, optionally scoped to one `kind`. `ApprovalActions` filters
   * this list to the one `subjectId` it was mounted for. */
  pending: async (kind?: string): Promise<ApprovalRequest[]> => {
    const data = await request<{ pendingApprovals: ApprovalRequest[] }>(PENDING_APPROVALS_QUERY, {
      kind: kind ?? null,
    });
    return data.pendingApprovals;
  },

  approve: async (approvalId: string): Promise<void> => {
    await request(APPROVE_REQUEST_MUTATION, { approvalId });
  },

  reject: async (approvalId: string, note = ""): Promise<void> => {
    await request(REJECT_REQUEST_MUTATION, { approvalId, note });
  },

  requestSubsidiaryMove: async (input: {
    subsidiaryId: string;
    erpInstanceId: string;
    erpCompanyId: string;
    switchOverOn: string;
    note?: string;
  }): Promise<void> => {
    await request(REQUEST_SUBSIDIARY_MOVE_MUTATION, { note: "", ...input });
  },
};
