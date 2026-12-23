export const WIZARD_STEPS = [1, 2, 3, 4, 5, 6, 7] as const;
export type WizardStep = (typeof WIZARD_STEPS)[number];

/** URL state of the Connect wizard: the open step and the saved draft it edits. */
export interface ConnectWizardSearch {
  step?: WizardStep;
  draftId?: string;
}

/** A step number, if it is one of the wizard's steps. */
export function toWizardStep(value: unknown): WizardStep | undefined {
  const n = typeof value === "string" ? Number(value) : value;
  return WIZARD_STEPS.find((s) => s === n);
}

const DRAFT_ID = /^[A-Za-z0-9-]{1,80}$/;

export function validateConnectWizardSearch(search: Record<string, unknown>): ConnectWizardSearch {
  const out: ConnectWizardSearch = {};
  const step = toWizardStep(search.step);
  if (step !== undefined) out.step = step;
  if (typeof search.draftId === "string" && DRAFT_ID.test(search.draftId)) out.draftId = search.draftId;
  return out;
}
