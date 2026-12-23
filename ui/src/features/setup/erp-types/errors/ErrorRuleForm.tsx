import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Button, Cluster, ErrorText, Field, Panel, Select, TextInput } from "@/components";
import type { ErrorRule, ErrorRuleInput } from "@/data/types";
import { actionLabel, EDITABLE_ACTIONS } from "../wording";
import { errorRuleSchema, toFormValues, toRuleInput, type ErrorRuleFormValues } from "./errorRuleSchema";
import styles from "./Errors.module.css";

interface ErrorRuleFormProps {
  /** The rule being edited, or undefined to add one. */
  rule?: ErrorRule;
  erpShortName: string;
  saving: boolean;
  saveError?: string;
  onSave: (rule: ErrorRuleInput) => void;
  onCancel: () => void;
}

export function ErrorRuleForm({
  rule,
  erpShortName,
  saving,
  saveError,
  onSave,
  onCancel,
}: ErrorRuleFormProps) {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<ErrorRuleFormValues>({
    resolver: zodResolver(errorRuleSchema),
    defaultValues: toFormValues(rule),
  });

  return (
    <Panel title={rule ? "Edit rule" : "Add rule"}>
      <form
        className={styles.form}
        noValidate
        onSubmit={(e) => {
          void handleSubmit((values) => {
            onSave(toRuleInput(values, rule));
          })(e);
        }}
      >
        <Field
          label={`When ${erpShortName} answers with`}
          hint={errors.statuses?.message ?? "HTTP status codes, or timeout, separated by commas"}
        >
          <TextInput
            mono
            placeholder="400, 422"
            aria-invalid={Boolean(errors.statuses)}
            {...register("statuses")}
          />
        </Field>
        <Field label="And the message contains" hint={errors.messageContains?.message ?? "Optional"}>
          <TextInput placeholder="does not exist" maxLength={200} {...register("messageContains")} />
        </Field>
        <Field label="We treat it as">
          <Select {...register("action")}>
            {EDITABLE_ACTIONS.map((a) => (
              <option key={a} value={a}>
                {actionLabel(a, erpShortName).label}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Resellers are told"
          hint={errors.resellerMessage?.message ?? "Leave empty to tell them nothing"}
        >
          <TextInput maxLength={300} {...register("resellerMessage")} />
        </Field>
        {saveError && (
          <p role="alert">
            <ErrorText>Couldn't save. {saveError}</ErrorText>
          </p>
        )}
        <Cluster>
          <Button type="submit" variant="primary" disabled={saving}>
            {saving ? "Saving…" : "Save to draft"}
          </Button>
          <Button onClick={onCancel}>Cancel</Button>
        </Cluster>
      </form>
    </Panel>
  );
}
