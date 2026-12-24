import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { clsx } from "clsx";
import { useMemo } from "react";
import { useForm } from "react-hook-form";
import { Button, Caption, ErrorText, Field, Select, TextInput } from "@/components";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import { keys } from "@/data/subsidiaries/queries";
import type { ConnectionOption, SubsidiaryDetail } from "@/data/subsidiaries/types";
import { plural } from "@/lib/format";
import { HEALTH } from "@/lib/health";
import {
  addSubsidiarySchema,
  firstFreeCompany,
  toAddInput,
  type AddSubsidiaryFormValues,
} from "./addSubsidiarySchema";
import { COUNTRIES, LANGUAGES, TIME_ZONES } from "./options";
import styles from "./Subsidiaries.module.css";

function connectionSub(c: ConnectionOption): string {
  const health = c.health === "working" ? "" : ` · ${HEALTH[c.health].label}`;
  return `${c.typeName} · used by ${plural(c.subsidiaryCount, "subsidiary", "subsidiaries")}${health}`;
}

export function AddSubsidiaryForm({
  connections,
  onCancel,
  onAdded,
}: {
  connections: ConnectionOption[];
  onCancel: () => void;
  onAdded: (added: SubsidiaryDetail) => void;
}) {
  const queryClient = useQueryClient();
  const schema = useMemo(() => addSubsidiarySchema(connections), [connections]);
  const first = connections[0];
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<AddSubsidiaryFormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      country: "US",
      language: "en-US",
      timeZone: "America/New_York",
      currency: "USD",
      connectionId: first?.id ?? "",
      companyId: firstFreeCompany(first),
      salesOrg: "",
      channel: "",
      division: "",
    },
  });

  const add = useMutation({
    mutationFn: subsidiariesApi.addSubsidiary,
    onSuccess: (added) => {
      queryClient.setQueryData(keys.detail(added.id), added);
      void queryClient.invalidateQueries({ queryKey: keys.all });
      onAdded(added);
    },
  });

  const connectionId = watch("connectionId");
  const companyId = watch("companyId");
  const conn = connections.find((c) => c.id === connectionId);
  const connectionField = register("connectionId");

  return (
    <form
      className={styles.addForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((values) => {
          if (conn) add.mutate(toAddInput(values, conn));
        })(e);
      }}
    >
      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>Company</legend>
        <Field label="Name" hint={errors.name?.message}>
          <TextInput aria-invalid={Boolean(errors.name)} maxLength={120} {...register("name")} />
        </Field>
        <div className={styles.twoColumns}>
          <Field label="Country">
            <Select {...register("country")}>
              {COUNTRIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Language for resellers">
            <Select {...register("language")}>
              {LANGUAGES.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Time zone">
            <Select {...register("timeZone")}>
              {TIME_ZONES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Currency" hint={errors.currency?.message}>
            <TextInput
              mono
              maxLength={3}
              aria-invalid={Boolean(errors.currency)}
              {...register("currency")}
            />
          </Field>
        </div>
      </fieldset>

      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>ERP connection</legend>
        <Caption as="p">
          A subsidiary uses one ERP connection. Several subsidiaries can share one.{" "}
          <Link to="/setup/connections/new">Connect a new ERP</Link>
        </Caption>
        <div className={styles.choices}>
          {connections.map((c) => (
            <label key={c.id} className={clsx(styles.card, c.id === connectionId && styles.cardOn)}>
              <input
                type="radio"
                className={styles.radio}
                value={c.id}
                {...connectionField}
                onChange={(e) => {
                  void connectionField.onChange(e);
                  setValue("companyId", firstFreeCompany(c));
                  // SAP has no per-company currency to read (no list to read at all) —
                  // the connection's own default is the best available hint. Editable
                  // either way; this just seeds a sensible starting value.
                  if (c.companyKind === "sap" && c.currency) setValue("currency", c.currency);
                }}
              />
              <span className={styles.cardText}>
                <span className={styles.strong}>{c.name}</span>
                <Caption>{connectionSub(c)}</Caption>
              </span>
            </label>
          ))}
        </div>
        {errors.connectionId && <ErrorText>{errors.connectionId.message}</ErrorText>}
      </fieldset>

      {conn?.companyKind === "list" && conn.companies.length > 0 && (
        <fieldset className={styles.fieldset}>
          <legend className={styles.legend}>ERP company</legend>
          <Caption as="p">
            Read from {conn.erpShortName} just now. Each ERP company can belong to only one subsidiary here.
          </Caption>
          <div className={styles.choices}>
            {conn.companies.map((co) => (
              <label
                key={co.id}
                className={clsx(
                  styles.company,
                  co.usedBy && styles.companyUsed,
                  co.id === companyId && styles.cardOn,
                )}
              >
                <input
                  type="radio"
                  className={styles.radio}
                  value={co.id}
                  disabled={co.usedBy !== null}
                  {...register("companyId")}
                />
                <span className={styles.companyId}>{co.id}</span>
                <span className={styles.grow}>{co.name}</span>
                <Caption>{co.usedBy ? "In use" : "Free"}</Caption>
              </label>
            ))}
          </div>
          {errors.companyId && <ErrorText>{errors.companyId.message}</ErrorText>}
        </fieldset>
      )}

      {conn?.companyKind === "list" && conn.companies.length === 0 && (
        <fieldset className={styles.fieldset}>
          <legend className={styles.legend}>ERP company</legend>
          <Caption as="p">
            {conn.erpShortName} has no company list we can read here, so type it.
          </Caption>
          <Field label={conn.companyLabel} hint={errors.companyId?.message}>
            <TextInput mono aria-invalid={Boolean(errors.companyId)} {...register("companyId")} />
          </Field>
        </fieldset>
      )}

      {conn?.companyKind === "sap" && (
        <fieldset className={styles.fieldset}>
          <legend className={styles.legend}>ERP company: SAP sales area</legend>
          <Caption as="p">
            SAP has no list we can read here, so type them. A test order confirms them.
          </Caption>
          <div className={styles.threeColumns}>
            <Field label="Sales organization" hint={errors.salesOrg?.message}>
              <TextInput
                mono
                placeholder="e.g. 1030"
                maxLength={4}
                aria-invalid={Boolean(errors.salesOrg)}
                {...register("salesOrg")}
              />
            </Field>
            <Field label="Distribution channel" hint={errors.channel?.message}>
              <TextInput
                mono
                placeholder="e.g. 10"
                maxLength={2}
                aria-invalid={Boolean(errors.channel)}
                {...register("channel")}
              />
            </Field>
            <Field label="Division" hint={errors.division?.message}>
              <TextInput
                mono
                placeholder="e.g. 00"
                maxLength={2}
                aria-invalid={Boolean(errors.division)}
                {...register("division")}
              />
            </Field>
          </div>
        </fieldset>
      )}

      {add.error && (
        <p role="alert">
          <ErrorText>Couldn't add it. {add.error.message}</ErrorText>
        </p>
      )}
      <div className={styles.footer}>
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={add.isPending}>
          {add.isPending ? "Adding…" : "Add subsidiary"}
        </Button>
      </div>
    </form>
  );
}
