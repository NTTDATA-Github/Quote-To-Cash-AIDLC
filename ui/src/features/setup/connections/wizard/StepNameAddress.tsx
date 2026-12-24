import { zodResolver } from "@hookform/resolvers/zod";
import { clsx } from "clsx";
import { Controller, useForm } from "react-hook-form";
import { ErrorText, Field, TextInput } from "@/components";
import { nameAddressSchema, toNameAddressPatch, type NameAddressValues } from "./schemas";
import { useStepSave, type StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

const ENVIRONMENT_OPTIONS = [
  { value: "sandbox", label: "Test system" },
  { value: "production", label: "Live system" },
] as const;

export function StepNameAddress({ draft, type }: StepProps) {
  const save = useStepSave(2);
  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<NameAddressValues>({
    resolver: zodResolver(nameAddressSchema),
    defaultValues: { name: draft.name, address: draft.address, environment: draft.environment ?? "" },
  });
  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((values) => {
          save.mutate({ draftId: draft.id, patch: toNameAddressPatch(values) });
        })(e);
      }}
    >
      <div>
        <h1 className={styles.stepTitle}>Name it and tell us where it is</h1>
        <p className={styles.stepIntro}>Your IT team can give you the web address.</p>
      </div>
      <Field
        label="Connection name"
        hint={errors.name?.message ?? "Only your team sees this. You can change it later."}
      >
        <TextInput
          className={styles.big}
          maxLength={80}
          aria-invalid={Boolean(errors.name)}
          {...register("name")}
        />
      </Field>
      <Field
        label={`Web address of your ${type.shortName} system`}
        hint={errors.address?.message ?? "It usually starts with https:// and ends in .com or .cloud"}
      >
        <TextInput
          className={styles.big}
          type="url"
          inputMode="url"
          aria-invalid={Boolean(errors.address)}
          {...register("address")}
        />
      </Field>
      <div className={styles.group}>
        <span className={styles.groupLabel}>Is this a test or a live system?</span>
        <Controller
          control={control}
          name="environment"
          render={({ field }) => (
            <div role="group" aria-label="Is this a test or a live system?" className={styles.toggles}>
              {ENVIRONMENT_OPTIONS.map((o) => (
                <button
                  key={o.value}
                  type="button"
                  aria-pressed={field.value === o.value}
                  className={clsx(styles.toggle, field.value === o.value && styles.toggleOn)}
                  onClick={() => {
                    field.onChange(o.value);
                  }}
                >
                  {o.label}
                </button>
              ))}
            </div>
          )}
        />
        {errors.environment && <ErrorText>{errors.environment.message}</ErrorText>}
      </div>
      <WizardFooter step={2} draftId={draft.id} pending={save.isPending} error={save.error?.message} />
    </form>
  );
}
