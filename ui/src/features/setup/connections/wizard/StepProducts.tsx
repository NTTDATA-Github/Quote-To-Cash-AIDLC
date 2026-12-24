import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { Button, ErrorText, Table, TextInput } from "@/components";
import { connectionsApi } from "@/data/connections/api";
import type { ProductMatchResult } from "@/data/connections/types";
import { plural } from "@/lib/format";
import { matchedText } from "./steps";
import { productsSchema, toProductsPatch, type ProductsValues } from "./schemas";
import { useSetDraft, useStepSave, type StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

export function StepProducts({ draft, type }: StepProps) {
  const save = useStepSave(6);
  const setDraft = useSetDraft();
  const erp = type.shortName;
  const {
    register,
    control,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<ProductsValues>({
    resolver: zodResolver(productsSchema),
    defaultValues: {
      products: draft.products.map((p) => ({ productId: p.productId, erpCode: p.erpCode ?? "" })),
    },
  });
  const codes = useWatch({ control, name: "products" });

  /** Puts the matched codes into the form, keeping codes typed for other products. */
  const applyMatches = (result: ProductMatchResult) => {
    setDraft(result.draft);
    for (const m of result.matched) {
      const i = draft.products.findIndex((p) => p.productId === m.productId);
      if (i >= 0) setValue(`products.${i}.erpCode`, m.erpCode, { shouldValidate: true });
    }
  };
  const upload = useMutation({ mutationFn: connectionsApi.uploadProductMatches, onSuccess: applyMatches });
  const copy = useMutation({ mutationFn: connectionsApi.copyProductMatches, onSuccess: applyMatches });
  const copySource = type.copySource;

  return (
    <form
      className={styles.stepForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((values) => {
          save.mutate({ draftId: draft.id, patch: toProductsPatch(values) });
        })(e);
      }}
    >
      <div>
        <h1 className={styles.stepTitle}>Match portal products to your codes</h1>
        <p className={styles.stepIntro}>
          Resellers order using portal product names. Tell us the code for each one in your {erp}. Orders with
          an unmatched product are held, never guessed.
        </p>
      </div>
      <div className={styles.row}>
        <label className={styles.upload}>
          {upload.isPending ? "Reading the spreadsheet…" : "Upload a spreadsheet"}
          <input
            type="file"
            accept=".csv,.txt,text/csv,text/plain"
            className="visually-hidden"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              copy.reset();
              upload.mutate({ draftId: draft.id, file });
            }}
          />
        </label>
        {copySource && (
          <Button
            disabled={copy.isPending}
            onClick={() => {
              upload.reset();
              copy.mutate({ draftId: draft.id });
            }}
          >
            {copy.isPending ? "Copying…" : `Copy from ${copySource.label}`}
          </Button>
        )}
      </div>
      <p className={styles.hint}>
        The spreadsheet is a CSV file with two columns: the portal product code, then your code in {erp}.
      </p>
      {upload.data && (
        <p role="status" className={styles.ok}>
          {matchedText(upload.data.matched.length, "from the spreadsheet")}
          {upload.data.skippedRows > 0 &&
            ` ${plural(upload.data.skippedRows, "row")} matched no portal product and ${upload.data.skippedRows === 1 ? "was" : "were"} skipped.`}
        </p>
      )}
      {copy.data && copySource && (
        <p role="status" className={styles.ok}>
          {matchedText(copy.data.matched.length, `from ${copySource.label}`)}
        </p>
      )}
      {(upload.error ?? copy.error) && (
        <p role="alert">
          <ErrorText>{(upload.error ?? copy.error)?.message}</ErrorText>
        </p>
      )}
      <Table label="Product codes" headers={["Product in the portal", `Your code in ${erp}`, "Unit"]}>
        {draft.products.map((p, i) => {
          const fieldError = errors.products?.[i]?.erpCode;
          const empty = !codes[i]?.erpCode.trim();
          return (
            <tr key={p.productId}>
              <td>{p.name}</td>
              <td>
                <TextInput
                  mono
                  className={styles.codeInput}
                  aria-label={`Your code in ${erp} for ${p.name}`}
                  aria-invalid={Boolean(fieldError)}
                  maxLength={40}
                  {...register(`products.${i}.erpCode`)}
                />
                {fieldError && <ErrorText as="div">{fieldError.message}</ErrorText>}
                {!fieldError && empty && <span className={styles.unmatched}>Not matched yet</span>}
              </td>
              <td>{p.unit}</td>
            </tr>
          );
        })}
      </Table>
      <WizardFooter step={6} draftId={draft.id} pending={save.isPending} error={save.error?.message} />
    </form>
  );
}
