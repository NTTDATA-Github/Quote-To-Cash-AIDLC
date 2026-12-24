import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { Button, Caption, ErrorText, Field, Select, TextInput } from "@/components";
import { resellersApi } from "@/data/resellers/api";
import { keys } from "@/data/resellers/queries";
import { MAX_ENDPOINTS, type RegisteredReseller, type TestResult } from "@/data/resellers/types";
import type { SubsidiarySummary } from "@/data/subsidiaries/types";
import styles from "./Resellers.module.css";
import { isHttpsUrl, registerSchema, suggestResellerId, type RegisterFormValues } from "./validation";
import { testResultText, UPDATE_LABEL } from "./wording";

const REGISTER_UPDATES = ["confirmed", "shipped", "invoiced", "cancelled"] as const;

function EndpointTest({ url }: { url: string }) {
  const test = useMutation({ mutationFn: resellersApi.testUrl });
  const [result, setResult] = useState<TestResult | null>(null);
  return (
    <>
      <Button
        disabled={test.isPending || !isHttpsUrl(url.trim())}
        onClick={() => {
          test.mutate(url.trim(), { onSuccess: setResult });
        }}
      >
        Send test
      </Button>
      {result && (
        <span role="status" className={result.ok ? styles.ok : styles.bad}>
          {testResultText(result)}
        </span>
      )}
    </>
  );
}

export function RegisterResellerForm({
  subsidiaries,
  onCancel,
  onRegistered,
  onDirtyChange,
}: {
  subsidiaries: SubsidiarySummary[];
  onCancel: () => void;
  onRegistered: (result: RegisteredReseller) => void;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const queryClient = useQueryClient();
  const {
    register,
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, dirtyFields, isDirty },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      name: "",
      resellerId: "",
      contactEmail: "",
      buysFrom: [{ subsidiaryId: "", erpCustomerId: "" }],
      endpoints: [{ url: "" }],
      updateTypes: [...REGISTER_UPDATES],
      orderApi: true,
      orderFiles: false,
    },
  });
  const buysFrom = useFieldArray({ control, name: "buysFrom" });
  const endpoints = useFieldArray({ control, name: "endpoints" });

  const registerReseller = useMutation({
    mutationFn: resellersApi.register,
    onSuccess: (result) => {
      queryClient.setQueryData(keys.detail(result.reseller.id), result.reseller);
      void queryClient.invalidateQueries({ queryKey: keys.list });
      onRegistered(result);
    },
  });

  const nameField = register("name");
  const rows = watch("buysFrom");
  const urls = watch("endpoints");

  useEffect(() => {
    onDirtyChange?.(isDirty);
  }, [isDirty, onDirtyChange]);

  return (
    <form
      className={styles.registerForm}
      noValidate
      onSubmit={(e) => {
        void handleSubmit((v) => {
          registerReseller.mutate({
            id: v.resellerId,
            name: v.name,
            contactEmail: v.contactEmail,
            buysFrom: v.buysFrom.map((b) => ({
              subsidiaryId: b.subsidiaryId,
              erpCustomerId: b.erpCustomerId || null,
            })),
            endpoints: v.endpoints.map((x) => x.url).filter(Boolean),
            updateTypes: v.updateTypes,
            orderApi: v.orderApi,
            orderFiles: v.orderFiles,
          });
        })(e);
      }}
    >
      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>Reseller</legend>
        <Field label="Name" hint={errors.name?.message}>
          <TextInput
            maxLength={120}
            aria-invalid={Boolean(errors.name)}
            {...nameField}
            onChange={(e) => {
              void nameField.onChange(e);
              // Suggest an ID from the name until the operator types one.
              if (!dirtyFields.resellerId) setValue("resellerId", suggestResellerId(e.target.value));
            }}
          />
        </Field>
        <div className={styles.twoColumns}>
          <Field
            label="Reseller ID"
            hint={
              errors.resellerId?.message ??
              "Permanent. Used in their API calls. Lowercase letters, digits and _, starting with tnt_."
            }
          >
            <TextInput
              mono
              placeholder="e.g. tnt_harbor"
              maxLength={40}
              aria-invalid={Boolean(errors.resellerId)}
              {...register("resellerId")}
            />
          </Field>
          <Field label="Contact email" hint={errors.contactEmail?.message}>
            <TextInput
              type="email"
              placeholder="e.g. orders@harbor.example"
              aria-invalid={Boolean(errors.contactEmail)}
              {...register("contactEmail")}
            />
          </Field>
        </div>
      </fieldset>

      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>Subsidiaries they buy from</legend>
        <Caption as="p">
          The ERP customer ID is the reseller's customer number in that subsidiary's ERP. Orders to a
          subsidiary without one are held until it's filled in.
        </Caption>
        {buysFrom.fields.map((f, i) => {
          const picked = subsidiaries.find((s) => s.id === rows[i]?.subsidiaryId);
          const rowErrors = errors.buysFrom?.[i];
          return (
            <div key={f.id} className={styles.buysRow}>
              <Field
                label={`Subsidiary ${i + 1}`}
                hint={rowErrors?.subsidiaryId?.message ?? picked?.connectionName}
              >
                <Select
                  aria-invalid={Boolean(rowErrors?.subsidiaryId)}
                  {...register(`buysFrom.${i}.subsidiaryId`)}
                >
                  <option value="">Pick a subsidiary</option>
                  {subsidiaries.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={`ERP customer ID ${i + 1}`} hint={rowErrors?.erpCustomerId?.message}>
                <TextInput
                  mono
                  maxLength={40}
                  placeholder="e.g. 10100007"
                  aria-invalid={Boolean(rowErrors?.erpCustomerId)}
                  {...register(`buysFrom.${i}.erpCustomerId`)}
                />
              </Field>
              <Button
                aria-label={`Remove subsidiary ${i + 1}`}
                className={styles.remove}
                onClick={() => {
                  buysFrom.remove(i);
                }}
              >
                ×
              </Button>
            </div>
          );
        })}
        {errors.buysFrom?.root?.message && <ErrorText>{errors.buysFrom.root.message}</ErrorText>}
        {errors.buysFrom?.message && <ErrorText>{errors.buysFrom.message}</ErrorText>}
        <Button
          className={styles.alignStart}
          onClick={() => {
            buysFrom.append({ subsidiaryId: "", erpCustomerId: "" });
          }}
        >
          + Add subsidiary
        </Button>
      </fieldset>

      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>Where we send updates</legend>
        <Caption as="p">
          Up to {MAX_ENDPOINTS} endpoints. Every update is signed; the signing secret is shown once after you
          register.
        </Caption>
        {endpoints.fields.map((f, i) => (
          <div key={f.id} className={styles.endpointRow}>
            <Field label={`Webhook URL ${i + 1}`} hint={errors.endpoints?.[i]?.url?.message}>
              <TextInput
                mono
                placeholder="https://harbor.example/webhooks/orders"
                aria-invalid={Boolean(errors.endpoints?.[i]?.url)}
                {...register(`endpoints.${i}.url`)}
              />
            </Field>
            <EndpointTest url={urls[i]?.url ?? ""} />
            {endpoints.fields.length > 1 && (
              <Button
                aria-label={`Remove webhook URL ${i + 1}`}
                onClick={() => {
                  endpoints.remove(i);
                }}
              >
                ×
              </Button>
            )}
          </div>
        ))}
        <Button
          className={styles.alignStart}
          disabled={endpoints.fields.length >= MAX_ENDPOINTS}
          onClick={() => {
            endpoints.append({ url: "" });
          }}
        >
          + Add endpoint
        </Button>
        <div className={styles.checks} role="group" aria-label="Updates they get">
          {REGISTER_UPDATES.map((t) => (
            <label key={t} className={styles.check}>
              <input type="checkbox" value={t} {...register("updateTypes")} />
              {UPDATE_LABEL[t]}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className={styles.fieldset}>
        <legend className={styles.legend}>How they send orders</legend>
        <label className={styles.option}>
          <input type="checkbox" {...register("orderApi")} />
          <span>
            <span className={styles.optionTitle}>Order API</span>
            <Caption>An API key is created when you register. You see it once.</Caption>
          </span>
        </label>
        <label className={styles.option}>
          <input type="checkbox" {...register("orderFiles")} />
          <span>
            <span className={styles.optionTitle}>Purchase order files</span>
            <Caption>Excel or CSV. You set up their file format after registering.</Caption>
          </span>
        </label>
        {errors.orderApi?.message && <ErrorText>{errors.orderApi.message}</ErrorText>}
      </fieldset>

      {registerReseller.error && (
        <p role="alert">
          <ErrorText>Couldn't register them. {registerReseller.error.message}</ErrorText>
        </p>
      )}
      <div className={styles.footer}>
        <Button onClick={onCancel}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={registerReseller.isPending}>
          {registerReseller.isPending ? "Registering…" : "Register reseller"}
        </Button>
      </div>
    </form>
  );
}
