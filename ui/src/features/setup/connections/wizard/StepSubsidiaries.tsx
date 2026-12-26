import { zodResolver } from "@hookform/resolvers/zod";
import { useMemo } from "react";
import { useFieldArray, useForm, useWatch } from "react-hook-form";
import { Button, ErrorText, Table, TextInput } from "@/components";
import {
  codeFieldsFor,
  emptySubsidiaryRow,
  subsidiariesSchema,
  toSubsidiariesPatch,
  toSubsidiaryRows,
  type SubsidiariesValues,
  type SubsidiaryRow,
} from "./schemas";
import { useStepSave, type StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

type CodeField = ReturnType<typeof codeFieldsFor>[number];

const COLUMN: Record<CodeField, { header: string; aria: string; size: "code4" | "code2" }> = {
  salesOrg: { header: "Sales organization", aria: "Sales organization", size: "code4" },
  channel: { header: "Distribution channel", aria: "Channel", size: "code2" },
  division: { header: "Division", aria: "Division", size: "code2" },
  subsidiaryId: { header: "Subsidiary ID", aria: "Subsidiary ID", size: "code4" },
};

export function StepSubsidiaries({ draft, type }: StepProps) {
  const save = useStepSave(4);
  const fields = codeFieldsFor(type.id);
  const schema = useMemo(() => subsidiariesSchema(type.id), [type.id]);
  const initialRows: SubsidiaryRow[] =
    draft.subsidiaries.length > 0 ? toSubsidiaryRows(draft.subsidiaries) : [emptySubsidiaryRow()];
  const {
    register,
    control,
    handleSubmit,
    formState: { errors },
  } = useForm<SubsidiariesValues>({ resolver: zodResolver(schema), defaultValues: { rows: initialRows } });
  const rows = useFieldArray({ control, name: "rows", keyName: "key" });
  const names = useWatch({ control, name: "rows" });
  const isSap = type.id === "sap-s4";

  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((values) => {
          save.mutate({ draftId: draft.id, patch: toSubsidiariesPatch(values, type.id) });
        })(e);
      }}
    >
      <div>
        <h1 className={styles.stepTitleSmall}>Which subsidiaries use this {type.shortName} system?</h1>
        <p className={styles.stepIntro}>
          {isSap
            ? "One SAP system can hold several companies. Each subsidiary gets its own sales area, so its orders land in the right place."
            : `One ${type.shortName} account can hold several companies. Each subsidiary gets its own ${type.shortName} subsidiary ID, so its orders land in the right place.`}
        </p>
      </div>
      <Table
        label="Subsidiaries and their ERP codes"
        headers={[
          "Subsidiary",
          ...fields.map((f) => COLUMN[f].header),
          <span key="a" className="visually-hidden">
            Actions
          </span>,
        ]}
      >
        {rows.fields.map((row, i) => {
          // A blank (not just unset) name should still fall back to the placeholder label.
          // eslint-disable-next-line @typescript-eslint/prefer-nullish-coalescing
          const name = names[i]?.name.trim() || `row ${i + 1}`;
          const rowErrors = errors.rows?.[i];
          return (
            <tr key={row.key}>
              <td>
                <TextInput
                  aria-label={`Subsidiary name, row ${i + 1}`}
                  placeholder="Subsidiary name"
                  maxLength={80}
                  aria-invalid={Boolean(rowErrors?.name)}
                  {...register(`rows.${i}.name`)}
                />
                {rowErrors?.name && <ErrorText as="div">{rowErrors.name.message}</ErrorText>}
              </td>
              {fields.map((f) => (
                <td key={f}>
                  <TextInput
                    mono
                    className={styles[COLUMN[f].size]}
                    aria-label={`${COLUMN[f].aria} for ${name}`}
                    aria-invalid={Boolean(rowErrors?.[f])}
                    {...register(`rows.${i}.${f}`)}
                  />
                  {rowErrors?.[f] && <ErrorText as="div">{rowErrors[f].message}</ErrorText>}
                </td>
              ))}
              <td>
                {rows.fields.length > 1 && (
                  <Button
                    size="small"
                    aria-label={`Remove ${name}`}
                    onClick={() => {
                      rows.remove(i);
                    }}
                  >
                    Remove
                  </Button>
                )}
              </td>
            </tr>
          );
        })}
      </Table>
      {errors.rows?.root && <ErrorText>{errors.rows.root.message}</ErrorText>}
      <div className={styles.row}>
        <Button
          onClick={() => {
            rows.append(emptySubsidiaryRow());
          }}
        >
          + Add a subsidiary
        </Button>
        <span className={styles.hint}>
          {/* BE-33: this used to claim a live check against {type.shortName} that never
           * ran. We don't verify these IDs yet — a typo here only shows up as failed
           * orders after go-live, so double-check the number before continuing. */}
          We don&apos;t check these against {type.shortName} yet — double-check the{" "}
          {isSap ? "sales area codes" : "subsidiary ID"} before you continue.
        </span>
      </div>
      <WizardFooter step={4} draftId={draft.id} pending={save.isPending} error={save.error?.message} />
    </form>
  );
}
