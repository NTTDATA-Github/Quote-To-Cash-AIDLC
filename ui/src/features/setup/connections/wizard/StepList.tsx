import { Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { Check } from "lucide-react";
import { WIZARD_STEPS, type WizardStep } from "./search";
import { STEP_INFO, stepMark } from "./steps";
import styles from "./Wizard.module.css";

const MARK_WORD = { done: "done", current: "current step", next: "not started" } as const;

interface StepListProps {
  current: WizardStep;
  /** The furthest step that may be opened; later steps are not links yet. */
  reached: number;
  draftId?: string;
  typeName?: string;
}

export function StepList({ current, reached, draftId, typeName }: StepListProps) {
  return (
    <nav aria-label="Setup steps" className={styles.steps}>
      <p className={styles.stepsTitle}>Connect your ERP</p>
      <ol className={styles.stepItems}>
        {WIZARD_STEPS.map((n) => {
          const mark = stepMark(n, current);
          const info = STEP_INFO[n];
          const content = (
            <>
              <span className={clsx(styles.dot, styles[mark])} aria-hidden="true">
                {mark === "done" ? <Check size={14} /> : n}
              </span>
              <span className={styles.stepText}>
                <span className={styles.stepLabel}>{info.label}</span>
                <span className={styles.stepSub}>{n === 1 && typeName ? typeName : info.sub}</span>
                <span className="visually-hidden">({MARK_WORD[mark]})</span>
              </span>
            </>
          );
          return (
            <li key={n}>
              {draftId && n <= reached ? (
                <Link
                  to="/setup/connections/new"
                  search={{ step: n, draftId }}
                  className={clsx(styles.stepRow, mark === "current" && styles.stepCurrent)}
                  aria-current={mark === "current" ? "step" : undefined}
                >
                  {content}
                </Link>
              ) : (
                <span
                  className={clsx(styles.stepRow, mark === "current" && styles.stepCurrent)}
                  aria-current={mark === "current" ? "step" : undefined}
                >
                  {content}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
