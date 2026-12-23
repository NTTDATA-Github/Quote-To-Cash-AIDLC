import { toWizardStep, type WizardStep } from "./search";

interface StepInfo {
  label: string;
  /** Shown under the label in the side list. Step 1 shows the chosen ERP instead. */
  sub: string;
  tip: string;
}

export const STEP_INFO: Record<WizardStep, StepInfo> = {
  1: {
    label: "Choose the ERP",
    sub: "Not chosen yet",
    tip: "Each ERP is set up once and reused. Picking SAP fills in how orders are sent and how statuses are read.",
  },
  2: {
    label: "Name and address",
    sub: "Where their system lives",
    tip: "A test system is a safe copy of your live one. If you have one, connect it first.",
  },
  3: {
    label: "Sign-in",
    sub: "How we log in",
    tip: "Use a dedicated integration user with only the rights to create and read sales orders. If its password changes in SAP, replace it here; we warn you the moment sign-in starts failing.",
  },
  4: {
    label: "Subsidiaries",
    sub: "Who uses this system",
    tip: "Sales areas belong to each subsidiary, not to the SAP system. Wrong codes are the most common reason orders bounce.",
  },
  5: {
    label: "Field mapping",
    sub: "Standard or custom",
    tip: "Mapping is saved for this connection only. Most teams keep the standard and change a field only when their SAP needs it.",
  },
  6: {
    label: "Products",
    sub: "Match product codes",
    tip: "You can add more matches any time. New products show up here when a held order needs one.",
  },
  7: {
    label: "Test and go live",
    sub: "Nothing is sent yet",
    tip: "Go live sends real orders from now on. You can pause the connection at any time.",
  },
};

/** The step's tip, naming the chosen ERP. Step 1 comes before the choice. */
export function tipFor(step: WizardStep, erp: string): string {
  const { tip } = STEP_INFO[step];
  return step === 1 ? tip : tip.replaceAll("SAP", erp);
}

export type StepMark = "done" | "current" | "next";

/** Steps before the current one are done, as in the design. */
export function stepMark(n: WizardStep, current: WizardStep): StepMark {
  if (n === current) return "current";
  return n < current ? "done" : "next";
}

/** "Matched 2 products from Northwind, US." after an upload or a copy. */
export function matchedText(count: number, from: string): string {
  if (count === 0) return `No products matched ${from}.`;
  return `Matched ${count} ${count === 1 ? "product" : "products"} ${from}.`;
}

/** The step to show: the one in the URL, but never past the furthest step the draft reached. */
export function shownStep(requested: WizardStep | undefined, reachedStep: number | undefined): WizardStep {
  if (reachedStep === undefined) return 1;
  const reached = toWizardStep(Math.min(7, Math.max(1, reachedStep))) ?? 1;
  if (requested === undefined || requested > reached) return reached;
  return requested;
}
