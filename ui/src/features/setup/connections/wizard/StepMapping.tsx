import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Controller, useForm, useWatch } from "react-hook-form";
import { Badge, ButtonLink, Caption, Table } from "@/components";
import { queries } from "@/data/queries";
import { MappingChatPanel } from "@/features/setup/erp-types/mapping/MappingChatPanel";
import { isReadOnly, pickVersion } from "@/features/setup/erp-types/useErpType";
import { plural } from "@/lib/format";
import { ChoiceCard } from "./ChoiceCard";
import { mappingSchema, type MappingValues } from "./schemas";
import { useStepSave, type StepProps } from "./useStepSave";
import styles from "./Wizard.module.css";
import { WizardFooter } from "./WizardFooter";

export function StepMapping({ draft, type }: StepProps) {
  const save = useStepSave(5);
  const { control, handleSubmit } = useForm<MappingValues>({
    resolver: zodResolver(mappingSchema),
    defaultValues: { mapping: draft.mapping },
  });
  const mapping = useWatch({ control, name: "mapping" });
  const erp = type.shortName;
  // The same standard mapping document Field Mapping's own page chats about (BE-13) — the
  // open draft if there is one, else the live version, same as "View the standard mapping"
  // already resolves to. Additive only: while this is loading or errors, the step's own
  // form and save/gating below are completely unaffected.
  const erpType = useQuery(queries.erpType(type.id));
  const mappingVersion = erpType.data ? pickVersion(erpType.data) : undefined;
  return (
    <>
      <form
        className={styles.stepForm}
        noValidate
        onSubmit={(e) => {
          void handleSubmit((values) => {
            save.mutate({ draftId: draft.id, patch: { mapping: values.mapping } });
          })(e);
        }}
      >
        <div>
          <h1 className={styles.stepTitle}>Field mapping for this connection</h1>
          <p className={styles.stepIntro}>
            Mapping belongs to this connection. Start from the {erp} standard, or change it for this system
            only. Other connections are never affected.
          </p>
        </div>
        <Controller
          control={control}
          name="mapping"
          render={({ field }) => (
            <div className={styles.group} role="group" aria-label="Field mapping">
              <ChoiceCard
                selected={field.value === "standard"}
                onSelect={() => {
                  field.onChange("standard");
                }}
                title={
                  <>
                    Follow the {erp} standard mapping<span className={styles.tag}>Default</span>
                  </>
                }
              >
                {plural(type.standardFieldCount, "field")}. When the {erp} standard is updated, this
                connection gets the update.
              </ChoiceCard>
              <ChoiceCard
                selected={field.value === "custom"}
                onSelect={() => {
                  field.onChange("custom");
                }}
                title="Customise for this connection"
              >
                Starts as a copy of the standard. Fields you do not change keep following it.
              </ChoiceCard>
            </div>
          )}
        />
        <Link to="/setup/erp-types/$typeId/mapping" params={{ typeId: type.id }}>
          View the standard mapping
        </Link>
        {mapping === "custom" && (
          <>
            <Table
              label="Customised field mapping"
              headers={[`Field in ${erp} order`, "We fill it with", "Source"]}
            >
              {type.mappingPreview.map((row) => (
                <tr key={row.erpField}>
                  <td>{row.erpField}</td>
                  <td>{row.filledWith}</td>
                  <td>
                    {row.source === "standard" ? (
                      <Badge tone="success">Follows standard</Badge>
                    ) : (
                      <Badge tone="progress">Changed here</Badge>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
            <div className={styles.row}>
              <ButtonLink to="/setup/erp-types/$typeId/mapping" params={{ typeId: type.id }}>
                Edit all fields
              </ButtonLink>
              <Caption>Reset any field to the standard later.</Caption>
            </div>
          </>
        )}
        <WizardFooter step={5} draftId={draft.id} pending={save.isPending} error={save.error?.message} />
      </form>
      {/* Outside the step's own <form> (never nested forms, per HTML's own rule): the same
       * real mapping chat panel Field Mapping's own page uses (BE-13), so operators never
       * have to leave the wizard to ask about the mapping. */}
      {mappingVersion && (
        <MappingChatPanel
          key={`${type.id}-${mappingVersion.version}`}
          typeId={type.id}
          version={mappingVersion.version}
          erpShortName={erp}
          readOnly={isReadOnly(mappingVersion)}
          fieldLabel={null}
          fieldId={null}
        />
      )}
    </>
  );
}
