import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Button, Cluster, Dialog, ErrorText, Field, QueryState, Select, TextInput } from "@/components";
import { subsidiariesApi } from "@/data/subsidiaries/api";
import { keys, queries } from "@/data/subsidiaries/queries";
import type { ConnectionOption, ErpCompanyRef, SubsidiaryDetail } from "@/data/subsidiaries/types";
import { todayIso } from "./dates";
import { moveSchema, type MoveFormValues } from "./moveSchema";
import styles from "./Subsidiaries.module.css";

function toCompanyRef(v: MoveFormValues, kind: ConnectionOption["companyKind"]): ErpCompanyRef {
  return kind === "sap"
    ? { kind: "sap", salesOrg: v.salesOrg, channel: v.channel || null, division: v.division || null }
    : { kind: "list", companyId: v.companyId };
}

export function ChangeConnectionDialog({
  subsidiary,
  onClose,
}: {
  subsidiary: SubsidiaryDetail;
  onClose: () => void;
}) {
  const connections = useQuery(queries.connections());
  const queryClient = useQueryClient();
  const today = todayIso();
  // A subsidiary with no connection yet gets one directly, no approval (BE-09: only
  // *changing* an existing route needs it) — this dialog also doubles as "set up ERP
  // routing" for that state.
  const isFirstRoute = subsidiary.connection === null;
  const list = connections.data ?? [];
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<MoveFormValues>({
    resolver: zodResolver(moveSchema(today, isFirstRoute, list)),
    defaultValues: {
      toConnectionId: "",
      switchOverOn: today,
      note: "",
      companyId: "",
      salesOrg: "",
      channel: "",
      division: "",
    },
  });
  const toConnectionId = watch("toConnectionId");
  const target = list.find((c) => c.id === toConnectionId);

  const move = useMutation({
    mutationFn: (values: MoveFormValues) => {
      const kind = target?.companyKind ?? "list";
      const company = toCompanyRef(values, kind);
      return isFirstRoute
        ? subsidiariesApi.setRoute({
            subsidiaryId: subsidiary.id,
            connectionId: values.toConnectionId,
            company,
          })
        : subsidiariesApi.requestMove({
            subsidiaryId: subsidiary.id,
            toConnectionId: values.toConnectionId,
            company,
            switchOverOn: values.switchOverOn,
            note: values.note,
          });
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.detail(saved.id), saved);
      onClose();
    },
  });

  return (
    <Dialog
      title={isFirstRoute ? "Set up where orders go" : "Change where orders go"}
      description={
        isFirstRoute
          ? `${subsidiary.name} has no ERP connection yet. Picking one takes effect right away.`
          : `${subsidiary.name} uses ${subsidiary.connection?.name}. The move needs approval and happens on the switch-over date. Orders already in progress keep reading from the old connection.`
      }
      onClose={onClose}
    >
      <QueryState query={connections}>
        {() => (
          <form
            className={styles.dialogForm}
            noValidate
            onSubmit={(e) => {
              void handleSubmit((values) => {
                move.mutate(values);
              })(e);
            }}
          >
            <Field label={isFirstRoute ? "Connection" : "Move to"} hint={errors.toConnectionId?.message}>
              <Select aria-invalid={Boolean(errors.toConnectionId)} {...register("toConnectionId")}>
                <option value="">Pick a connection</option>
                {list
                  .filter((c) => c.id !== subsidiary.connection?.id)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </Select>
            </Field>
            {target?.companyKind === "sap" ? (
              <div className={styles.threeColumns}>
                <Field label="Sales organization" hint={errors.salesOrg?.message}>
                  <TextInput
                    mono
                    maxLength={4}
                    aria-invalid={Boolean(errors.salesOrg)}
                    {...register("salesOrg")}
                  />
                </Field>
                <Field label="Distribution channel" hint={errors.channel?.message}>
                  <TextInput
                    mono
                    maxLength={2}
                    aria-invalid={Boolean(errors.channel)}
                    {...register("channel")}
                  />
                </Field>
                <Field label="Division" hint={errors.division?.message}>
                  <TextInput
                    mono
                    maxLength={2}
                    aria-invalid={Boolean(errors.division)}
                    {...register("division")}
                  />
                </Field>
              </div>
            ) : (
              target && (
                <Field label={target.companyLabel} hint={errors.companyId?.message}>
                  <TextInput mono aria-invalid={Boolean(errors.companyId)} {...register("companyId")} />
                </Field>
              )
            )}
            {!isFirstRoute && (
              <Field label="Switch-over date" hint={errors.switchOverOn?.message ?? "Today or later"}>
                <TextInput
                  type="date"
                  min={today}
                  aria-invalid={Boolean(errors.switchOverOn)}
                  {...register("switchOverOn")}
                />
              </Field>
            )}
            {!isFirstRoute && (
              <Field label="Note for the approver" hint={errors.note?.message ?? "Optional"}>
                <TextInput maxLength={500} {...register("note")} />
              </Field>
            )}
            {move.error && (
              <p role="alert">
                <ErrorText>Couldn't send it. {move.error.message}</ErrorText>
              </p>
            )}
            <Cluster>
              <Button type="submit" variant="primary" disabled={move.isPending}>
                {move.isPending ? "Saving…" : isFirstRoute ? "Save" : "Send for approval"}
              </Button>
              <Button onClick={onClose}>Cancel</Button>
            </Cluster>
          </form>
        )}
      </QueryState>
    </Dialog>
  );
}
