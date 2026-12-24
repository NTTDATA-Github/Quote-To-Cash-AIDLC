import { zodResolver } from "@hookform/resolvers/zod";
import { Link } from "@tanstack/react-router";
import { Controller, useForm } from "react-hook-form";
import { ErrorText } from "@/components";
import type { ConnectionDraft, WizardErpType } from "@/data/connections/types";
import { ChoiceCard } from "./ChoiceCard";
import { chooseErpSchema, type ChooseErpValues } from "./schemas";
import { useStepSave } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

export function StepChooseErp({ draft, types }: { draft?: ConnectionDraft; types: WizardErpType[] }) {
  const save = useStepSave(1);
  const {
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<ChooseErpValues>({
    resolver: zodResolver(chooseErpSchema),
    defaultValues: { typeId: draft?.typeId ?? "" },
  });
  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit(({ typeId }) => {
          save.mutate({ draftId: draft?.id, patch: { typeId } });
        })(e);
      }}
    >
      <div>
        <h1 className={styles.stepTitle}>Which ERP do you use?</h1>
        <p className={styles.stepIntro}>
          Pick yours. We already know how it works, so most of the setup is done for you.
        </p>
      </div>
      <Controller
        control={control}
        name="typeId"
        render={({ field }) => (
          <div className={styles.cards} role="group" aria-label="Your ERP">
            {types.map((t) => (
              <ChoiceCard
                key={t.id}
                title={t.name}
                selected={field.value === t.id}
                onSelect={() => {
                  field.onChange(t.id);
                }}
              >
                Ready to connect
              </ChoiceCard>
            ))}
            <Link to="/setup/erp-types/new" className={styles.choiceLink}>
              <span className={styles.choiceTitle}>Not in the list?</span>
              <span className={styles.choiceGo}>Set it up with the assistant →</span>
            </Link>
          </div>
        )}
      />
      {errors.typeId && <ErrorText>{errors.typeId.message}</ErrorText>}
      {draft && draft.subsidiaries.length > 0 && (
        <p className={styles.hint}>
          Choosing another ERP clears the subsidiaries and product codes you entered.
        </p>
      )}
      <WizardFooter step={1} draftId={draft?.id} pending={save.isPending} error={save.error?.message} />
    </form>
  );
}
