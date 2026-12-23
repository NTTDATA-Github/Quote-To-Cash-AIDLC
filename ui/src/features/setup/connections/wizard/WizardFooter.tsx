import { Button, ButtonLink, ErrorText } from "@/components";
import { toWizardStep, type WizardStep } from "./search";
import styles from "./Wizard.module.css";

interface WizardFooterProps {
  step: WizardStep;
  draftId?: string;
  pending: boolean;
  error?: string;
  /** "Continue" by default; "Go live" on the last step. */
  submitLabel?: string;
  pendingLabel?: string;
  disabled?: boolean;
}

/** Back and Continue. Continue submits the step's form, which validates and saves it. */
export function WizardFooter({
  step,
  draftId,
  pending,
  error,
  submitLabel = "Continue",
  pendingLabel = "Saving…",
  disabled,
}: WizardFooterProps) {
  const back = toWizardStep(step - 1);
  return (
    <div className={styles.footerWrap}>
      {error && (
        <p role="alert">
          <ErrorText>{error}</ErrorText>
        </p>
      )}
      <div className={styles.footer}>
        {back && draftId ? (
          <ButtonLink to="/setup/connections/new" search={{ step: back, draftId }}>
            Back
          </ButtonLink>
        ) : (
          <span />
        )}
        <Button type="submit" variant="primary" disabled={pending || disabled === true}>
          {pending ? pendingLabel : submitLabel}
        </Button>
      </div>
    </div>
  );
}
