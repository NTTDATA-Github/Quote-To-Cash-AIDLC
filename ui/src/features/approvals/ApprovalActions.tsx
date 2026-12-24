/*
 * FE-09's shared approve/reject pattern (BE-01: one real workflow behind both surfaces,
 * not two bespoke "waiting for approval" UIs) — an ERP type's draft (Overview page) and a
 * subsidiary's pending connection move (Subsidiary detail) both mount this, keyed by their
 * own `kind`/`subjectId`. It shows nothing when there is no PENDING request for that
 * subject — which is the honest state for a subsidiary until its own data is wired to the
 * real backend (BE-09); see the component's own note below for why that's not a bug here.
 *
 * Authorization is enforced on the server (BE-01's own point) — hiding the buttons here is
 * just not showing a control that would fail anyway, never the only check.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge, Button, Caption, Cluster, ErrorText } from "@/components";
import { useAuth } from "@/auth/AuthContext";
import { approvalsApi } from "@/data/approvals/api";

function pendingKey(kind: string) {
  return ["approvals", "pending", kind] as const;
}

export function ApprovalActions({
  kind,
  subjectId,
  onDecided,
}: {
  kind: string;
  subjectId: string;
  /** Called after a real approve/reject, so the page can refresh whatever it shows that
   * the decision changed (the draft's status, the subsidiary's route). */
  onDecided?: () => void;
}) {
  const { roles, username } = useAuth();
  const queryClient = useQueryClient();
  const [showReject, setShowReject] = useState(false);
  const [note, setNote] = useState("");

  const pending = useQuery({
    queryKey: pendingKey(kind),
    queryFn: () => approvalsApi.pending(kind),
  });
  const request = pending.data?.find((r) => r.subjectId === subjectId);

  const decide = useMutation({
    mutationFn: (input: { approvalId: string; action: "approve" | "reject"; note?: string }) =>
      input.action === "approve"
        ? approvalsApi.approve(input.approvalId)
        : approvalsApi.reject(input.approvalId, input.note),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: pendingKey(kind) });
      setShowReject(false);
      setNote("");
      onDecided?.();
    },
  });

  if (!request) return null;

  const isAdmin = roles.includes("ADMIN");
  const isOwnRequest = request.requestedBy === username;
  const canDecide = isAdmin && !isOwnRequest;

  return (
    <div role="status">
      <Cluster align="start">
        <Badge tone="progress">Waiting for approval — requested by {request.requestedBy}</Badge>
        {canDecide && !showReject && (
          <>
            <Button
              variant="primary"
              size="small"
              disabled={decide.isPending}
              onClick={() => {
                decide.mutate({ approvalId: request.approvalId, action: "approve" });
              }}
            >
              Approve
            </Button>
            <Button
              variant="danger"
              size="small"
              disabled={decide.isPending}
              onClick={() => {
                setShowReject(true);
              }}
            >
              Reject
            </Button>
          </>
        )}
        {!canDecide && (
          <Caption>
            {isOwnRequest
              ? "You requested this — someone else must approve it."
              : "Only an admin can approve or reject this."}
          </Caption>
        )}
      </Cluster>
      {showReject && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            decide.mutate({ approvalId: request.approvalId, action: "reject", note });
          }}
        >
          <Cluster>
            <input
              value={note}
              placeholder="Why? (optional)"
              onChange={(e) => {
                setNote(e.target.value);
              }}
            />
            <Button type="submit" variant="danger" size="small" disabled={decide.isPending}>
              Confirm reject
            </Button>
            <Button
              size="small"
              onClick={() => {
                setShowReject(false);
              }}
            >
              Cancel
            </Button>
          </Cluster>
        </form>
      )}
      {decide.error && <ErrorText>{decide.error.message}</ErrorText>}
    </div>
  );
}
