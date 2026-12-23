import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { connectionsApi } from "@/data/connections/api";
import { connectionKeys } from "@/data/connections/queries";
import type { ConnectionDraft, DraftPatch, WizardErpType } from "@/data/connections/types";
import { RejectedError } from "@/data/client";
import { toWizardStep, type WizardStep } from "./search";

/** What every step after the first works on. */
export interface StepProps {
  draft: ConnectionDraft;
  type: WizardErpType;
}

/**
 * Saves a step's answers to the draft (creating the draft on step 1), then opens the
 * next step. The URL carries the draft ID, so a reload resumes here.
 */
export function useStepSave(step: WizardStep) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: async ({ draftId, patch }: { draftId?: string; patch: DraftPatch }) => {
      if (draftId) return connectionsApi.saveDraft({ id: draftId, patch, reachedStep: step + 1 });
      if (!patch.typeId) throw new RejectedError("Pick your ERP to continue.");
      return connectionsApi.createDraft({ typeId: patch.typeId });
    },
    onSuccess: (draft) => {
      queryClient.setQueryData(connectionKeys.draft(draft.id), draft);
      void navigate({
        to: "/setup/connections/new",
        search: { step: toWizardStep(step + 1) ?? step, draftId: draft.id },
      });
    },
  });
}

/** Keeps the cached draft in step with an answer from the API. */
export function useSetDraft() {
  const queryClient = useQueryClient();
  return (draft: ConnectionDraft) => {
    queryClient.setQueryData(connectionKeys.draft(draft.id), draft);
  };
}
